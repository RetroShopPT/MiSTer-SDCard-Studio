/*
 * MiSTer SDCard Studio 2.x -- ARM64 native transfer experiment.
 * This module accepts ONLY already-opened directory file descriptors.
 * No disk enumeration, mounting, formatting, command execution or privileges.
 * Never use for production unless validation and performance justify it.
 */
#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#if !defined(__APPLE__) || !defined(__aarch64__)
#error "This experimental file is macOS ARM64 only."
#endif

typedef struct {
    const char *path;          /* Relative UTF-8 path */
    unsigned char sha256[32];  /* Expected digest from trusted manifest */
} StudioEntry;

/* Return nonzero to stop; user context is owned by Python. */
typedef int (*StudioPoll)(void *ctx, uint64_t completed, uint32_t file_index, uint64_t total);
enum { STUDIO_SUCCESS = 0, STUDIO_CANCELLED = 1, STUDIO_FAILED = 2 };
#define BLOCK_BYTES (1024u * 1024u)

static int fail(char *reason, size_t reason_len, const char *kind, const char *path) {
    if (reason && reason_len) {
        snprintf(reason, reason_len, "%s — %.190s (errno=%d)",
                 kind, path ? path : "", errno);
    }
    return STUDIO_FAILED;
}

static int file_fd(int root_fd, dev_t root_device, const char *path, int flags,
                   char *reason, size_t reason_len) {
    /* Keep an owned dirfd per path component. Never follow links. */
    if (!path || !*path) {
        errno = EINVAL;
        return -1;
    }
    size_t bytes = strnlen(path, PATH_MAX + 1);
    if (bytes > PATH_MAX || path[0] == '/') {
        errno = ENAMETOOLONG;
        return -1;
    }
    char *value = malloc(bytes + 1);
    if (!value) return -1;
    memcpy(value, path, bytes + 1);
    int current = dup(root_fd);
    if (current < 0) { free(value); return -1; }

    char *component = value;
    int opened = -1;
    for (char *p = value; ; ++p) {
        if (*p != '/' && *p != 0) continue;
        int last = (*p == 0);
        *p = 0;
        if (*component == 0 || !strcmp(component, ".") || !strcmp(component, "..")) {
            errno = EINVAL;
            goto cleanup;
        }
        int mode = last ? flags : (O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        opened = openat(current, component, mode, 0644);
        if (opened < 0) goto cleanup;
        struct stat st;
        if (fstat(opened, &st) < 0) goto cleanup;
        if (st.st_dev != root_device ||
            (last ? !S_ISREG(st.st_mode) : !S_ISDIR(st.st_mode))) {
            errno = EXDEV;
            goto cleanup;
        }
        close(current);
        current = opened;
        opened = -1;
        if (last) {
            free(value);
            return current;
        }
        component = p + 1;
    }

cleanup:
    {
        int saved = errno;
        if (opened >= 0) close(opened);
        close(current);
        free(value);
        errno = saved;
    }
    (void)reason;
    (void)reason_len;
    return -1;
}

static int run_poll(StudioPoll cb, void *ctx, uint64_t done, uint32_t index,
                    uint64_t total) {
    return cb && cb(ctx, done, index, total) ? STUDIO_CANCELLED : STUDIO_SUCCESS;
}

static int write_all(int fd, const unsigned char *buffer, size_t length) {
    size_t done = 0;
    while (done < length) {
        ssize_t n = write(fd, buffer + done, length - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        done += (size_t)n;
    }
    return 0;
}

int studio_native_transfer(int source_root, int target_root, const StudioEntry *entries,
                           size_t count, uint64_t expected_total, int verify_only,
                           StudioPoll poll, void *ctx, char *error, size_t error_size,
                           uint64_t *completed_out) {
    if (error && error_size) error[0] = 0;
    if (completed_out) *completed_out = 0;
    if ((count && !entries) || count > UINT32_MAX || source_root < 0 ||
        target_root < 0 || (verify_only != 0 && verify_only != 1)) {
        return fail(error, error_size, "Argumentos inválidos", "");
    }

    struct stat ss, ds;
    if (fstat(source_root, &ss) || fstat(target_root, &ds) ||
        !S_ISDIR(ss.st_mode) || !S_ISDIR(ds.st_mode)) {
        return fail(error, error_size, "Diretórios inválidos", "");
    }
    if (!verify_only && ss.st_dev == ds.st_dev && ss.st_ino == ds.st_ino) {
        errno = EINVAL;
        return fail(error, error_size, "Origem igual ao destino", "");
    }

    unsigned char *buffer = malloc(BLOCK_BYTES);
    if (!buffer) return fail(error, error_size, "Sem memória", "");

    uint64_t completed = 0;
    int status = STUDIO_SUCCESS;
    for (size_t i = 0; i < count; ++i) {
        const StudioEntry *item = &entries[i];
        if (!item->path) {
            status = fail(error, error_size, "Nome vazio", "");
            break;
        }
        if (run_poll(poll, ctx, completed, (uint32_t)i, expected_total)) {
            status = STUDIO_CANCELLED;
            break;
        }
        int source = -1, target = -1;
        if (!verify_only) {
            source = file_fd(source_root, ss.st_dev, item->path,
                             O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, error, error_size);
            if (source < 0) {
                status = fail(error, error_size, "Origem inválida", item->path);
                goto next_file;
            }
        }
        target = file_fd(target_root, ds.st_dev, item->path,
                         verify_only ? (O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
                         : (O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC),
                         error, error_size);
        if (target < 0) {
            status = fail(error, error_size, "Destino inválido", item->path);
            goto next_file;
        }
        int reader = verify_only ? target : source;
        struct stat initial, final;
        if (fstat(reader, &initial) < 0 || initial.st_size < 0) {
            status = fail(error, error_size, "Tamanho inválido", item->path);
            goto next_file;
        }

        CC_SHA256_CTX sha;
        if (!CC_SHA256_Init(&sha)) {
            status = fail(error, error_size, "SHA-256 indisponível", item->path);
            goto next_file;
        }
        uint64_t nfile = 0, length = (uint64_t)initial.st_size;
        while (nfile < length) {
            size_t remaining = length - nfile < BLOCK_BYTES ? (size_t)(length - nfile) : BLOCK_BYTES;
            ssize_t n = read(reader, buffer, remaining);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) {
                status = fail(error, error_size, "Leitura incompleta", item->path);
                break;
            }
            if ((uint64_t)n > expected_total - completed) {
                errno = EOVERFLOW;
                status = fail(error, error_size, "Total excedido", item->path);
                break;
            }
            if (!verify_only && write_all(target, buffer, (size_t)n)) {
                status = fail(error, error_size, "Escrita incompleta", item->path);
                break;
            }
            if (!CC_SHA256_Update(&sha, buffer, (CC_LONG)n)) {
                status = fail(error, error_size, "Falha de SHA-256", item->path);
                break;
            }
            nfile += (uint64_t)n;
            completed += (uint64_t)n;
            /* Preserve the final-block integrity check even after a stop request. */
            if (nfile < length &&
                run_poll(poll, ctx, completed, (uint32_t)i, expected_total)) {
                status = STUDIO_CANCELLED;
                break;
            }
        }
        if (status == STUDIO_SUCCESS) {
            unsigned char actual[32];
            if (fstat(reader, &final) < 0 || final.st_size != initial.st_size ||
                !CC_SHA256_Final(actual, &sha)) {
                status = fail(error, error_size, "Ficheiro alterado", item->path);
            } else if (memcmp(item->sha256, actual, 32)) {
                errno = EILSEQ;
                status = fail(error, error_size, "SHA-256 divergente", item->path);
            } else if (run_poll(poll, ctx, completed, (uint32_t)i + 1, expected_total)) {
                status = STUDIO_CANCELLED;
            }
        }
next_file:
        if (target >= 0 && close(target) != 0 && status == STUDIO_SUCCESS)
            status = fail(error, error_size, "Falha ao fechar destino", item->path);
        if (source >= 0 && close(source) != 0 && status == STUDIO_SUCCESS)
            status = fail(error, error_size, "Falha ao fechar origem", item->path);
        if (status != STUDIO_SUCCESS) break;
    }
    if (status == STUDIO_SUCCESS && completed != expected_total) {
        errno = EINVAL;
        status = fail(error, error_size, "Total diferente", "");
    }
    if (completed_out) *completed_out = completed;
    free(buffer);
    return status;
}
