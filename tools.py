# Leitura da cópia de referência. Nunca executa programas nem segue atalhos do pacote.
import hashlib
import os
import re
import shutil
import stat
import tarfile
import tempfile
import time
import unicodedata
import zipfile
from pathlib import Path

_ms_boot_sha = "e2d46cf9fe1ec40ca2c9c7409870249f267e06f70e5736dc6d30b4e21fe62a64"
_ms_required = ("MiSTer", "menu.rbf", "linux/linux.img", "linux/uboot.img", "linux/zImage_dtb")
_ms_ignore = {".ds_store", "__macosx", ".spotlight-v100", ".trashes", ".fseventsd",
              ".temporaryitems", "system volume information", "$recycle.bin"}
_ms_chunk = 1024 * 1024


def _ms_source_checkpoint():
    # Keep cancellation cooperative even on entries without content.
    stop = getattr(_streaming, 'source_stop', None)
    if stop is not None and stop.is_set():
        raise Cancelled()


def _ms_open(p):
    # O_NONBLOCK impede que um FIFO substituído entretanto bloqueie a aplicação.
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f"Ficheiro irregular em {p.name}")
    return os.fdopen(fd, "rb")


def _ms_entry(name, directory, seen):
    while name.startswith("./"):
        name = name[2:]
    if directory and name in ("", "."):
        return None
    if directory and name.endswith("/"):
        name = name[:-1]
    parts = name.split("/")
    if (len(parts) > 128 or len(os.fsencode(name)) > 4096 or re.search(r'[\x00-\x1f\\:*?"<>|]', name)
            or any(not c or c.endswith((" ", ".")) or len(c.encode("utf-16-le")) > 510 for c in parts)):
        raise ValueError(f"Caminho incompatível com exFAT ou inseguro — {name[:180]}")
    if any(c.casefold() in _ms_ignore or c.startswith("._") for c in parts):
        return None
    # Verificar também as pastas implícitas, mesmo que o ZIP não as declare.
    for i in range(1, len(parts) + 1):
        path = "/".join(parts[:i])
        key = unicodedata.normalize("NFC", path.casefold())
        explicit = i == len(parts)
        kind = directory or not explicit
        old = seen.get(key)
        if old and (old[:2] != (path, kind) or (old[2] and explicit)):
            raise ValueError(f"Nomes duplicados ou incompatíveis no cartão — {path}")
        if not old or explicit:
            seen[key] = (path, kind, explicit)
    if len(seen) > 500000:
        raise ValueError("Demasiados ficheiros e pastas na origem.")
    return name


def _ms_checksum(source, stream, tick, filenames=None):
    base = source.name
    stem = base[:-7] if base.lower().endswith(".tar.gz") else source.stem
    hashes = set()
    for filename in (filenames or {stem + ".sha256", base + ".sha256", source.stem + ".sha256"}):
        sidecar = source.with_name(filename)
        if not os.path.lexists(sidecar):
            continue
        with _ms_open(sidecar) as f:
            raw = f.read(4097)
        line = raw.decode("utf-8-sig").strip()
        match = re.fullmatch(r"([0-9a-fA-F]{64})(?:[ \t]+\*?(.+))?", line)
        if len(raw) > 4096 or not match or (match[2] and Path(match[2]).name != base):
            raise ValueError(f"Soma SHA-256 inválida ou de outro arquivo em {filename}")
        hashes.add(match[1].lower())
    if hashes:
        size = os.fstat(stream.fileno()).st_size
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(_ms_chunk), b""):
            h.update(chunk)
            tick("A validar o arquivo", stream.tell() / max(1, size), base)
        if hashes != {h.hexdigest()}:
            raise ValueError("O SHA-256 do arquivo difere do valor de referência.")
        stream.seek(0)


def _ms_unpack(source, workspace, tick):
    _ms_source_checkpoint()
    is_zip = source.suffix.lower() == ".zip"
    if not is_zip and not source.name.lower().endswith((".tar.gz", ".tgz")):
        raise ValueError("Escolhe uma pasta da MiSTer, um ZIP ou um TAR.GZ.")
    workspace.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix="mister-", dir=workspace))
    try:
        seen = {}
        budget = shutil.disk_usage(dest).free - 1024**3
        with _ms_open(source) as stream:
            _ms_checksum(source, stream, tick)
            size = os.fstat(stream.fileno()).st_size
            archive = zipfile.ZipFile(stream) if is_zip else tarfile.open(fileobj=stream, mode="r|gz")
            with archive:
                for index, e in enumerate(archive.infolist() if is_zip else archive):
                    _ms_source_checkpoint()
                    if index >= 500000:
                        raise ValueError("Demasiadas entradas no arquivo.")
                    if is_zip:
                        name, directory, length = e.orig_filename, e.is_dir(), e.file_size
                        kind = stat.S_IFMT(e.external_attr >> 16)
                        safe = not (e.flag_bits & 1) and kind in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                    else:
                        name, directory, length = e.name, e.isdir(), e.size
                        safe = (e.isfile() or directory) and not e.issparse()
                    if not safe or length < 0 or (directory and length):
                        raise ValueError(f"Entrada especial, encriptada ou inválida — {name[:180]}")
                    rel = _ms_entry(name, directory, seen)
                    if rel is None:
                        continue
                    path = dest / rel
                    if directory:
                        path.mkdir(parents=True, exist_ok=True)
                        continue
                    budget -= max(4096, (length + 4095) // 4096 * 4096)
                    if budget < 0:
                        raise ValueError("Espaço insuficiente no Mac para extrair a cópia com segurança.")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    reader = archive.open(e) if is_zip else archive.extractfile(e)
                    with reader as incoming, path.open("xb") as out:
                        left = length
                        while left:
                            chunk = incoming.read(min(left, _ms_chunk))
                            if not chunk:
                                raise ValueError(f"Ficheiro incompleto — {rel}")
                            if out.write(chunk) != len(chunk):
                                raise ValueError(f"Escrita incompleta — {rel}")
                            left -= len(chunk)
                            tick("A extrair a cópia", stream.tell() / max(1, size), path.name)
                        if incoming.read(1):
                            raise ValueError(f"Tamanho inesperado — {rel}")
        _ms_source_checkpoint()
        return dest
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def _ms_scan(base, tick, initial, *, volume=False):
    choices = [base] if volume else [base, base / "content"]
    with os.scandir(base) as items:
        for entry in items:
            _ms_source_checkpoint()
            if entry.is_symlink():
                raise ValueError(f"Ligação simbólica na origem — {entry.name}")
            if not volume and entry.is_dir(follow_symlinks=False) and entry.name.casefold() not in _ms_ignore:
                p = Path(entry.path)
                choices.extend((p, p / "content"))
    candidates = [p for p in dict.fromkeys(choices) if not p.is_symlink() and not (p / "linux").is_symlink()
                  and all(not (p / f).is_symlink() and (p / f).is_file() for f in _ms_required)]
    if len(candidates) != 1:
        raise ValueError("Escolhe uma única cópia com MiSTer, menu.rbf e os três ficheiros de arranque na pasta linux.")
    root = candidates[0]
    files, dirs, seen = {}, [], {}
    initial[""] = _statmark(root)
    def visit(path, prefix):
        # Keep the exact scandir spelling and relative prefix. Avoid allocating
        # and resolving two Path objects for every entry; retain all checks.
        _ms_source_checkpoint()
        with os.scandir(path) as entries:
            for item in entries:
                meta = item.stat(follow_symlinks=False)
                directory = stat.S_ISDIR(meta.st_mode)
                if not directory and not stat.S_ISREG(meta.st_mode):
                    raise ValueError(f"Ligação ou ficheiro especial — {item.name}")
                rel = _ms_entry(prefix + item.name, directory, seen)
                if rel is None:
                    _ms_source_checkpoint()
                if rel is not None:
                    initial[rel] = _mark_tuple(meta)
                    tick("A analisar a origem", 0, f"{len(files):,} ficheiros".replace(",", " "))
                    if directory:
                        dirs.append(rel)
                        visit(item.path, rel + "/")
                    else:
                        files[rel] = meta.st_size
    visit(os.fspath(root), "")
    required_files = {k.casefold():v for k,v in files.items()}
    if any(not required_files.get(f.casefold()) for f in _ms_required):
        raise ValueError("Faltam ficheiros de arranque ou estão vazios.")
    return root, files, sorted(dirs, key=Path)


def prepare_source(source: Path, workspace: Path, report, initial=None):
    """O chamador mantém o workspace temporário até concluir a verificação do cartão."""
    source = Path(source)
    volume = workspace is None
    if volume: require(source.is_dir(), "Origem inválida.")
    else: workspace = Path(workspace)
    if source.is_symlink():
        raise ValueError("Seleciona a origem real em vez de uma ligação simbólica.")
    previous, last = None, 0.0
    def tick(phase, fraction, detail):
        nonlocal previous, last
        _ms_source_checkpoint()
        now = time.monotonic()
        if phase != previous or now - last >= 1:
            report(phase, min(1.0, max(0.0, fraction)), detail)
            previous, last = phase, now
    base = source if volume or source.is_dir() else _ms_unpack(source, workspace, tick)
    if initial is None: initial = {}
    root, files, dirs = _ms_scan(base, tick, initial, volume=volume)
    total, done = sum(files.values()), 0
    manifest, fingerprint = {}, hashlib.sha256()
    for directory in dirs:
        fingerprint.update(os.fsencode(directory) + b"/\0")
    priority = {"MiSTer", "menu.rbf", "linux", "MiSTer.ini"}
    for rel in sorted(files, key=lambda p: (p.split("/", 1)[0] not in priority, p)):
        _ms_source_checkpoint()
        digest, count = hashlib.sha256(), 0
        with _ms_open(root / rel) as f:
            for chunk in iter(lambda: f.read(_ms_chunk), b""):
                digest.update(chunk)
                count += len(chunk)
                done += len(chunk)
                tick("A verificar os ficheiros", done / total, rel)
        if count != files[rel]:
            raise ValueError(f"O ficheiro mudou durante a leitura — {rel}")
        manifest[rel] = digest.hexdigest()
        if rel.casefold() == "linux/uboot.img" and manifest[rel] != _ms_boot_sha:
            raise ValueError("O U-Boot desta cópia difere da versão validada para a DE10-Nano.")
        fingerprint.update(os.fsencode(rel) + b"\0" + digest.digest())
    _ms_source_checkpoint()
    report("Origem verificada", 1.0, f"{len(files):,} ficheiros".replace(",", " "))
    return root, manifest, dirs, total, fingerprint.hexdigest()

import errno
import os
import stat
import unicodedata


def clean_card(root, protected, guard, report):
    """Limpa metadados do Finder no volume confirmado pelo chamador."""
    def key(name):
        return unicodedata.normalize("NFC", str(name).casefold())

    saved = {key(name) for name in protected}
    skip = {".spotlight-v100", ".fseventsd", ".trashes", ".temporaryitems",
            "system volume information", "$recycle.bin"}
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    phase = "A limpar metadados do macOS"
    count = 0

    def visit(fd, prefix, in_meta):
        nonlocal count
        for name in os.listdir(fd):
            checkpoint()
            if name.casefold() in skip:
                continue
            rel = prefix + name
            try:
                entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if entry.st_dev != device:
                    continue
                if stat.S_ISDIR(entry.st_mode):
                    child = os.open(name, flags, dir_fd=fd)
                    try:
                        if not os.path.samestat(entry, os.fstat(child)):
                            continue
                        meta = in_meta or name == "__MACOSX"
                        before = count
                        visit(child, rel + "/", meta)
                        if (meta and (name == "__MACOSX" or count > before)
                                and key(rel) not in saved and not os.listdir(child)):
                            if os.path.samestat(entry, os.stat(name, dir_fd=fd, follow_symlinks=False)):
                                try:
                                    os.rmdir(name, dir_fd=fd)
                                except OSError as e:
                                    if e.errno != errno.ENOTEMPTY:
                                        raise
                    finally:
                        os.close(child)
                elif (stat.S_ISREG(entry.st_mode) and (name == ".DS_Store" or name.startswith("._"))
                      and key(rel) not in saved):
                    if os.path.samestat(entry, os.stat(name, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(name, dir_fd=fd)
                        count += 1
            except FileNotFoundError:
                # O Finder pode retirar um metadado entre a listagem e a leitura.
                continue

    checkpoint()
    with anchor(root,guard) as fd:
        device = os.fstat(fd).st_dev
        report(phase, 0.0, "A procurar ficheiros do Finder.")
        visit(fd, "", False)
    report(phase, 1.0, f"Ficheiros de metadados removidos — {count}")
    return count

# MiSTer SDCard Studio • serviço local. Nenhuma comunicação pela Internet.
import contextlib
import json
import plistlib
import signal
import socket
import struct
import subprocess
import sys

DU = '/usr/sbin/diskutil'
GIB = 1024**3
MIB = 1024**2
# Optional local SHA-256 values for additional protected VolumeUUIDs.
DENIED_HASHES = []
FUSION_ZIP_SHA='0c18c67b84b506f8a5414052eadfdf3b38c0d87631234f4be8af56d576a927f8'
FUSION_IMAGE_SHA='1ca45cbb210725c313d911d24ee66c8af31e90e3a576ba1c4fea69bbcaa397c4'

def check_fusion_archive(path):
    h=hashlib.sha256()
    with _ms_open(path) as f:
        require(os.fstat(f.fileno()).st_size==105940094,'Tamanho incorreto. Volta a descarregar o Mr. Fusion.')
        for chunk in iter(lambda:f.read(_ms_chunk),b''): h.update(chunk)
    require(h.hexdigest()==FUSION_ZIP_SHA,'O ZIP do Mr. Fusion mudou. Volta a descarregá-lo.')

def check_fusion_image(root,total,fp):
    require(total==125829120 and fp==FUSION_IMAGE_SHA,'A imagem não corresponde ao Mr. Fusion v2.10.')
    with _ms_open(root) as f:
        mbr=f.read(512)
    require(mbr[510:]==bytes((85,170)) and mbr[450]==11 and mbr[466]==162,'Arranque do Mr. Fusion inválido.')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def report(phase, fraction, detail):
    emit('progress', phase=phase, fraction=fraction, detail=detail)

class _VolumeBusy(ValueError):
    """Only diskutil verifyVolume reported the temporary unmount error."""

def launch(*args):
    # Limit only read-only metadata queries during discovery or manual
    # identification. Never interrupt diskutil eject or a write operation.
    limit = (12 if args[:2] in ((DU,'info'),(DU,'list')) and
             getattr(_streaming,'discovering',False) else None)
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=limit)
    except subprocess.TimeoutExpired as exc:
        # RuntimeError escapes the ordinary unsupported-volume filter, so the
        # user sees a failed scan rather than an empty list or a false success.
        raise RuntimeError('O macOS demorou a identificar os discos. Mantém o cartão ligado e tenta atualizar.') from exc
    if p.returncode:
        msg=(p.stderr or p.stdout).decode('utf-8','replace').strip()[-650:]
        if args[:2]==(DU,'verifyVolume') and re.search(
                rb'(?<![0-9])-69673(?![0-9])', (p.stderr or b'')+b'\n'+(p.stdout or b'')):
            raise _VolumeBusy('exFAT (-69673) · O macOS não conseguiu desmontar o volume para verificação.')
        raise ValueError(f'{Path(args[0]).name} {args[1]} ({p.returncode}) — {msg}')
    return p.stdout

def info(key):
    return plistlib.loads(launch(DU,'info','-plist',str(key)))

def csize(n):
    return (('%.1f GB' % (n/1e9)) if n>=1e9 else ('%.1f MB' % (n/1e6))).replace('.0 ', ' ').replace('.',',')

def number(n):
    return format(n,',').replace(',',' ')

def token(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

def services(usb):
    tree=plistlib.loads(launch('/usr/sbin/ioreg','-a','-r','-c','IOUSBHostDevice' if usb else 'IOBlockStorageDriver','-l'))
    out={}
    def visit(n,reader='',host=None):
        if n.get('IOObjectClass')=='IOUSBHostDevice':
            reader=n.get('USB Product Name') or n.get('IORegistryEntryName','')
            host=n.get('IORegistryEntryID')
        if n.get('IOObjectClass')=='IOMedia' and n.get('Whole') is True and n.get('IORegistryEntryID'):
            out[n.get('BSD Name')]=(n['IORegistryEntryID'],n.get('Size'),reader,host)
        for child in n.get('IORegistryEntryChildren',[]):
            visit(child,reader,host)
    for n in tree: visit(n)
    return out

def hardware(disk,a,hw,*,reading=False):
    if not (re.fullmatch(r'disk[1-9]\d*',disk) and a.get('DeviceIdentifier')==disk
            and a.get('DeviceNode')=='/dev/'+disk and a.get('WholeDisk') and a.get('RemovableMedia')
            and (reading or a.get('Writable')) and a.get('DeviceBlockSize')==512 and a.get('VirtualOrPhysical')=='Physical'
            and a.get('DeviceTreePath') and hw and hw[1]==a.get('Size') and GIB<=hw[1]<2**41):
        return None
    service,size,reader,host=hw
    bus=a.get('BusProtocol')
    if bus=='USB':
        if not (a.get('Internal') is False and host and
                re.search(r'\b(?:micro)?sd(?:hc|xc)?(?:\b|card)|\bcard[ \-]?reader\b',reader,re.I)):
            return None
    elif bus=='Secure Digital':
        reader='Leitor SD integrado'
    else:
        return None
    return dict(disk=disk,service=service,reader=reader,bus=bus,host=host,size=size,port=a['DeviceTreePath'])

def physical(disk,*,reading=False):
    require(re.fullmatch(r'disk[1-9]\d*',disk),'Identificador inválido.')
    whole=info(disk)
    hw=services(whole.get('BusProtocol')=='USB').get(disk)
    card=hardware(disk,whole,hw,reading=reading)
    require(card,'Cartão removido ou não elegível. Atualiza a lista.')
    if reading:
        # Distingue a autorização de leitura da destinada a uma instalação.
        card['readOnly']=True
        require(card['service'] and partsafe(whole,reading=True),
                'O volume está protegido. Não pode ser utilizado como origem.')
        _backup_size(card)
    return card,whole

def same(card):
    require(physical(card['disk'])[0]==card,'O cartão ou o leitor mudou. Operação interrompida.')

def partition(card,s):
    d=card['disk']
    x=info(d+s)
    require(x.get('ParentWholeDisk')==d and x.get('DeviceIdentifier')==d+s and not x.get('WholeDisk')
            and x.get('DeviceBlockSize')==512,'Partição inesperada.')
    return x

def partsafe(x,*,reading=False):
    label=x.get('VolumeName','').strip().casefold()
    typ=(x.get('Content','')+' '+x.get('FilesystemType','')).casefold()
    if reading and (x.get('MountPoint') and not x['MountPoint'].startswith('/Volumes/') or
                    'hfs' in typ or x.get('Bootable') and 'apple' in typ):
        return False
    return (not any(v in typ for v in ['apfs','apple_hfs','apple_corestorage','guid_partition_scheme','apple_boot','efi'])
            and not x.get('OSInternal') and not x.get('SystemImage') and not x.get('RAIDMaster')
            and hashlib.sha256(x.get('VolumeUUID','').upper().encode()).hexdigest() not in DENIED_HASHES and x.get('MountPoint')!='/'
            and (reading or label!='mister') and label not in {'macintosh hd','games','recovery','backup','backups','time machine'})

def snapshot(disk,*,reading=False):
    card,a=physical(disk,reading=True) if reading else physical(disk)
    names=plistlib.loads(launch(DU,'list','-plist',disk))['AllDisks']
    require(names and names[0]==disk and all(re.fullmatch(disk+r's[1-4]',n) for n in names[1:]),
            'Esquema de partições não suportado.')
    volumes=[a]+[partition(card,n[len(disk):]) for n in names[1:]]
    if reading:
        require(all(partsafe(v,reading=True) for v in volumes),
                'O volume está protegido. Não pode ser utilizado como origem.')
    else:
        require(all(partsafe(v) for v in volumes),'O volume está protegido. Não pode ser utilizado como destino.')
    data=[v for v in volumes if v.get('VolumeName') or v.get('FilesystemType')]
    labels=' + '.join(v.get('VolumeName') or 'Sem nome' for v in data) or 'Sem nome'
    layout=[tuple(v.get(k) for k in ('DeviceIdentifier','Content','VolumeName','VolumeUUID','Size','PartitionMapPartitionOffset')) for v in volumes]
    cid=token([card,layout])
    free=sum(v.get('FreeSpace',0) for v in data)
    known=bool(data) and all('FreeSpace' in v for v in data)
    used=sum(max(0,v.get('VolumeSize',v.get('TotalSize',0))-v.get('FreeSpace',0)) for v in data)
    fs=data[0].get('FilesystemName','') if data else 'Sem sistema de ficheiros'
    detail=(fs or 'Volume')+(' · '+csize(free)+' livres' if known else ' · utilização desconhecida')
    public=dict(id=cid,disk=disk,label=labels,capacity=csize(card['size']),reader=card['reader'],bus=card['bus'],
                used=csize(used) if known else '—',detail=detail)
    if reading: public['bytes']=card['size']
    return card,public,volumes

def list_cards(exclude=(),*,reading=False):
    rows=plistlib.loads(launch(DU,'list','-plist','physical'))['AllDisksAndPartitions']
    cards=[]
    for r in rows:
        if r.get('DeviceIdentifier') in exclude: continue
        try:
            cards.append(snapshot(r['DeviceIdentifier'],reading=reading)[1])
        except (OSError,ValueError,KeyError):
            continue
    return cards

def select(disk,cid):
    card,row,volumes=snapshot(disk)
    require(row['id']==cid,'O cartão foi trocado ou o conteúdo do volume mudou. Atualiza e volta a verificar.')
    return card,row,volumes

def check_source_location(source,volumes):
    real=source.resolve(strict=True)
    for v in volumes:
        if not v.get('MountPoint'): continue
        mount=Path(v['MountPoint']).resolve()
        require(real!=mount and mount not in real.parents and real not in mount.parents and
                real.stat().st_dev!=mount.stat().st_dev,'A origem e o destino não podem estar no mesmo cartão.')

def validate_space(cap,root,manifest,dirs):
    # O custo real dos ficheiros pequenos varia com a unidade de alocação do exFAT.
    cluster=131072 if cap>32*GIB else 32768
    n=sum(((root/p).stat().st_size+cluster-1)//cluster for p in manifest)
    need=(n+len(dirs)+1)*cluster+max(128*MIB,cap//100)
    require(cap>need,f'Capacidade insuficiente. A estimativa com a formatação é {csize(need)}.')

def mount_data(card,uuid):
    same(card)
    p=partition(card,'s1')
    path=Path(p.get('MountPoint') or '/')
    require(uuid and p.get('VolumeUUID')==uuid and p.get('FilesystemType')=='exfat'
            and p.get('VolumeName')=='MiSTer_Data' and path.parent==Path('/Volumes') and path.resolve()==path
            and info(path)['DeviceIdentifier']==card['disk']+'s1','Não foi possível confirmar a partição de dados.')
    return path

def geometry(part):
    return part['PartitionMapPartitionOffset'],part['Size']

def change_mbr(sector,p,q,size):
    require(len(sector)==512 and sector[-2:]==b'\x55\xaa' and not any(sector[478:510]),'MBR inesperado.')
    end=2
    for i,part in enumerate((p,q)):
        k=446+16*i
        start,length=struct.unpack_from('<II',sector,k+8)
        require(sector[k+4]==7 and length>0 and start>=end and (start+length)*512<=size,'Geometria MBR inválida.')
        require(geometry(part)==(start*512,length*512),'A tabela MBR diverge da geometria física do cartão.')
        end=start+length
    new=bytearray(sector)
    new[466]=0xa2
    return bytes(new)

def _raw_boot(card,p,q,image):
    """Os únicos dados binários gravados fora do sistema de ficheiros são o U-Boot
    verificado, o ambiente vazio e um byte de tipo na tabela de partições."""
    same(card)
    offset,limit=geometry(q)
    require(hashlib.sha256(image).hexdigest()==_ms_boot_sha,'U-Boot incorreto.')
    image=image+bytes(-len(image)%512)
    require(len(image)<=limit<=20*MIB,'Partição de arranque inesperada.')
    with _raw_device(card,'r+b') as f:
        old=f.read(512)
        new=change_mbr(old,p,q,card['size'])
        same(card)
        f.seek(offset)
        require(f.write(image)==len(image),'Gravação de arranque incompleta.')
        f.seek(offset)
        require(f.read(len(image))==image,'Erro ao reler o arranque.')
        f.seek(0)
        require(f.read(512)==old,'MBR alterado.')
        require(f.write(bytes(512))==512,'Erro ao limpar o ambiente U-Boot.')
        f.seek(0)
        require(f.write(new)==512,'MBR incompleto.')
        launch('/bin/sync')
        _ensure_dismounted(card)
        f.seek(0)
        require(f.read(1024)==new+bytes(512),'Erro na releitura do MBR.')
        f.seek(offset)
        require(f.read(len(image))==image,'Erro na releitura do U-Boot.')

def _send(sock,**kw):
    sock.sendall(json.dumps(kw).encode()+b'\n')

def _receive(stream):
    data=stream.readline(8192)
    require(data,'O pedido de preparação foi interrompido.')
    message=json.loads(data)
    if 'error' in message: raise ValueError(message['error'])
    return message

def _mounted(disk):
    # Não inspeciona ficheiros em volumes montados. Verifica unicamente a tabela de montagens.
    mounts=launch('/sbin/mount').decode('utf8','replace').splitlines()
    return any(re.match(r'^/dev/'+disk+r'(?:s\d+)* on ', line) for line in mounts)

def _throughput(n,size,elapsed):
    speed=n/max(elapsed,.001)
    if speed<=0: return csize(n)+' de '+csize(size)
    remain=max(0,round((size-n)/speed))
    eta=f'{remain//60} min {remain%60:02d} s' if remain>60 else f'{remain} s'
    return f'{csize(n)} de {csize(size)} · {speed/1e6:.1f} MB/s · faltam cerca de {eta}'

def _surface_pass(stream,size,reading,notify,confirm):
    # O último pedido pode ter menos de 1 MiB. Todos os acessos são alinhados a 512 bytes.
    require(size>0 and size%512==0,'Tamanho de cartão inválido.')
    zeros=bytes(MIB)
    start=last=check_time=time.monotonic()
    done=0
    name='A conferir a formatação' if reading else 'A formatar o cartão completo'
    base,span=(.35,.13) if reading else (.12,.23)
    confirm()
    stream.seek(0)
    notify(name,base,'Leitura integral dos setores' if reading else 'Escrita de zeros em todos os setores')
    while done<size:
        length=min(MIB,size-done)
        chunk=zeros if length==MIB else zeros[:length]
        if reading:
            require(stream.read(length)==chunk,'Falha na releitura do setor '+str(done//512)+'.')
        else:
            require(stream.write(chunk)==length,'Escrita incompleta no setor '+str(done//512)+'.')
        done+=length
        now=time.monotonic()
        if now-check_time>=12:
            confirm()
            check_time=now
        if now-last>1 or done==size:
            notify(name,base+span*done/size,_throughput(done,size,now-start))
            last=now
    confirm()

def _ensure_dismounted(card):
    same(card)
    require(not _mounted(card['disk']),'O volume continua em uso. Fecha as janelas que estiverem a usá-lo.')

def _authopen_fd(disk, writable, external):
    """Recebe apenas o descritor do nó físico solicitado. A autorização vai pelo stdin."""
    import fcntl
    require(isinstance(disk,str) and re.fullmatch(r'disk[1-9][0-9]*',disk)
            and type(writable) is bool and type(external) is bytes and len(external)==32,
            'Pedido de autorização inválido.')
    node='/dev/r'+disk
    mode=os.O_RDWR if writable else os.O_RDONLY
    args=['/usr/libexec/authopen','-stdoutpipe','-extauth','-o',str(mode),node]
    def denied():
        return PermissionError(errno.EPERM,'Operation not permitted',node)
    def check(ok):
        if not ok:
            raise denied()
    held=[]
    try:
        before=os.lstat(node)
        check(stat.S_ISCHR(before.st_mode))
        rx,tx=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
        with rx,tx:
            proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=tx,stderr=subprocess.DEVNULL,
                                  close_fds=True,cwd='/',env={'PATH':'/usr/bin:/bin:/usr/sbin:/sbin'})
            try:
                tx.close()
                # O authopen envia um único descritor. Uma resposta maior que o
                # buffer do socket fica sujeita ao mesmo limite de tempo.
                proc.communicate(input=external,timeout=120)
                check(proc.returncode==0)
            finally:
                if proc.poll() is None:
                    with contextlib.suppress(OSError):
                        proc.kill()
                    proc.wait()
                with contextlib.suppress(OSError):
                    proc.stdin.close()
            width=struct.calcsize('i')
            rx.settimeout(2)
            while True:
                data,ancillary,flags,_=rx.recvmsg(64,socket.CMSG_SPACE(width*8))
                valid=not flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
                for level,kind,payload in ancillary:
                    if (level,kind)!=(socket.SOL_SOCKET,socket.SCM_RIGHTS):
                        valid=False
                        continue
                    count=len(payload)//width
                    held.extend(struct.unpack(str(count)+'i',payload[:count*width]))
                    valid=valid and len(payload)==width
                check(valid and len(held)<=1)
                if not data:
                    check(not ancillary and len(held)==1)
                    break
                check(len(held)==1 and len(ancillary)==1)
                os.set_inheritable(held[0],False)
        fd=held[0]
        opened=os.fstat(fd)
        after=os.lstat(node)
        check(stat.S_ISCHR(opened.st_mode) and stat.S_ISCHR(after.st_mode)
              and before.st_rdev==opened.st_rdev==after.st_rdev
              and os.path.samestat(before,after) and os.path.samestat(opened,after))
        flags=fcntl.fcntl(fd,fcntl.F_GETFL)
        check((flags & os.O_ACCMODE)==mode and not flags & (os.O_APPEND|os.O_NONBLOCK)
              and not os.get_inheritable(fd))
        return held.pop()
    except (OSError,subprocess.SubprocessError):
        raise denied() from None
    finally:
        for fd in held:
            with contextlib.suppress(OSError):
                os.close(fd)



def _raw_device(card,mode):
    require(mode in ('rb','r+b'),'Modo de acesso desconhecido.')
    _ensure_dismounted(card)
    fd=_open_card_fd(card,mode=='r+b')
    try:
        f=os.fdopen(fd,mode,buffering=0)
    except BaseException:
        with contextlib.suppress(OSError): os.close(fd)
        raise
    try:
        require(stat.S_ISCHR(os.fstat(f.fileno()).st_mode),'Esperava o dispositivo físico do cartão.')
        _ensure_dismounted(card)
        return f
    except BaseException:
        f.close()
        raise

# Estas escolhas são capturadas por pedido. Não consultar preferências globais
# nem aceitar uma alteração pelo canal depois do pedido de autorização.
_LANGUAGES=('pt','en','es','fr','de','it','ja','hr','nl','fi','el','ko','nb','sv')
_DEFAULT_OPTIONS=('full','full')
_OPTION_KEYS={'eraseMode','verification'}

def _write_options(packet):
    erase,verification=packet.get('eraseMode','full'),packet.get('verification','full')
    require(erase in ('full','quick') and verification in ('full','data','off'),
            'Opções de gravação inválidas.')
    return erase,verification

def _current_options():
    job=vars(_streaming).get('job')
    return job.options if isinstance(job,Unit) else vars(_streaming).get('options',_DEFAULT_OPTIONS)

def _probe_command(options):
    return ({'task':'probe'} if options==_DEFAULT_OPTIONS else
            {'task':'probe','eraseMode':options[0],'verification':options[1]})

def _clear_old_gpt(device,size,length,confirm):
    # Não tocar na zona que será substituída pela imagem. Fora dela, só
    # invalidar cabeçalhos GPT antigos que poderiam reativar o esquema anterior.
    require(size>=length and size%512==0,'Tamanho de cartão inválido.')
    for offset in sorted({512,size-512}):
        if offset<length or offset>=size: continue
        confirm()
        device.seek(offset)
        block=device.read(512)
        require(len(block)==512,'Leitura incompleta no setor '+str(offset//512)+'.')
        if block[:8]==b'EFI PART':
            confirm()
            device.seek(offset)
            require(device.write(bytes(8)+block[8:])==512,'Falha ao limpar a assinatura da partição anterior.')

def _helper_run(sock,stream,identity,disk):
    # O processo autorizado só trabalha com o cartão desmontado. Nunca acede à origem.
    purpose=vars(_streaming).get('purpose','mister')
    require(purpose in ('mister','image','format'),'Modo inválido.')
    msg=_receive(stream)
    options=_current_options()
    erase,verification=options
    require(msg==_probe_command(options),'Operação inicial inválida.')
    card=physical(disk)[0]
    require(token(card)==identity,'O leitor ou o cartão mudou.')
    confirm=lambda:_ensure_dismounted(card)
    # O último close de um descritor de escrita pode voltar a montar o cartão.
    # A sondagem, as verificações de identidade e as duas passagens partilham o descritor.
    with _raw_device(card,'r+b') as device:
        require(len(device.read(512))==512,'O cartão não permitiu a leitura do primeiro setor.')
        _send(sock,ok='probe')
        command=_receive(stream)
        is_raw=purpose=='image'
        if purpose=='format':
            require(command=={'task':'format'},'A operação não foi confirmada.')
        elif is_raw:
            require(set(command)=={'task','length','digest'} and command['task']=='image','Imagem não confirmada.')
            length,digest=command['length'],command['digest']
            _flash_limits(card,length,digest)
        else:
            require(command=={'task':'full'},'A operação não foi confirmada.')
            image=stream.read(515141)
            require(len(image)==515141 and hashlib.sha256(image).hexdigest()==_ms_boot_sha,'Arranque inválido.')
        def send_progress(phase,fraction,detail):
            if verification!='full':
                fraction=.12+(fraction-.12)*(.36/.23)
            if purpose=='format':
                fraction=.12+(fraction-.12)*(.80/.36)
            _send(sock,phase=phase,fraction=fraction,detail=detail)
            if getattr(_streaming,'ack',False):
                require(_receive(stream)=={'task':'continue'},'Formatação interrompida.')
        if erase=='quick':
            confirm()
            send_progress('Formatação rápida',.12,'O espaço não utilizado pode conservar dados antigos.')
            confirm()
            if is_raw:
                # O mesmo descritor fica aberto entre o teste e a gravação.
                _send(sock,ok='surface')
                receipt=flash_receiver(sock,stream,card,length,digest,opened=device)
        else:
            _surface_pass(device,card['size'],False,send_progress,confirm)
            launch('/bin/sync')
            if verification=='full':
                _surface_pass(device,card['size'],True,send_progress,confirm)
            confirm()
    if is_raw and erase=='quick':
        _send(sock,**receipt)
        return
    _send(sock,ok='surface')
    if purpose=='format':
        # A autorização termina aqui. Não é aceite qualquer pedido de instalação.
        return
    if is_raw:
        confirm()
        return flash_receiver(sock,stream,card,length,digest)
    require(_receive(stream)=={'task':'boot'},'A criação das partições não foi confirmada.')
    confirm()
    p,q=partition(card,'s1'),partition(card,'s2')
    require(not p.get('MountPoint') and not q.get('MountPoint') and p['Size']>card['size']-64*MIB
            and len(image)<=q['Size']<=20*MIB,'Geometria inesperada para o arranque.')
    _raw_boot(card,p,q,image)
    _send(sock,ok='boot')

def _batch_validate(jobs):
    require(isinstance(jobs, list) and 1 <= len(jobs) <= 8, 'Seleciona entre um e oito cartões.')
    disks, identities, nonces = set(), set(), set()
    for job in jobs:
        require(isinstance(job, list) and len(job) == 3 and all(isinstance(s, str) for s in job),
                'Pedido de autorização inválido.')
        disk, identity, nonce = job
        require(re.fullmatch(r'disk[1-9][0-9]*', disk) and re.fullmatch('[0-9a-f]{64}', identity)
                and re.fullmatch('[0-9a-f]{48}', nonce), 'Identificação de cartão inválida.')
        require(disk not in disks and identity not in identities and nonce not in nonces,
                'O mesmo destino aparece mais de uma vez.')
        disks.add(disk)
        identities.add(identity)
        nonces.add(nonce)


def _probe_read_only(card):
    """Try one sector. Do not request rights, unmount or retain card data."""
    disk=card['disk']
    require(re.fullmatch(r'disk[1-9][0-9]*',disk),'Identificador inválido.')
    node='/dev/r'+disk
    same(card)
    before=os.lstat(node)
    require(stat.S_ISCHR(before.st_mode),'Esperava o dispositivo físico do cartão.')
    fd=os.open(node,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        current=os.fstat(fd)
        require(stat.S_ISCHR(current.st_mode) and current.st_rdev==before.st_rdev,'O dispositivo mudou.')
        same(card)
        checkpoint()
        require(len(os.read(fd,512))==512,'O cartão não permitiu a leitura do primeiro setor.')
        same(card)
    finally:
        os.close(fd)


def _access_helper(sock, stream, identity, disk):
    """Teste limitado ao primeiro setor. A resposta nunca contém bytes do cartão."""
    require(_receive(stream) == {'task':'access'}, 'Operação inicial inválida.')
    card = physical(disk)[0]
    require(token(card) == identity, 'O leitor ou o cartão mudou.')
    fd = _open_card_fd(card,False)
    try:
        require(stat.S_ISCHR(os.fstat(fd).st_mode), 'Esperava o dispositivo físico do cartão.')
        same(card)
        require(len(os.read(fd,512)) == 512, 'O cartão não permitiu a leitura do primeiro setor.')
        same(card)
    finally:
        os.close(fd)
    _send(sock,ok='access')


def _batch_prompt(items,purpose='mister',options=_DEFAULT_OPTIONS):
    require(purpose in ('mister','image','backup','access','format'),'Modo inválido.')
    targets = ' · '.join(card['disk'] + ' (' + csize(card['size']) + ')' for card, cid in items)
    language=getattr(_streaming,'language','pt')
    if purpose=='backup':
        require(len(items)==1 and items[0][0].get('readOnly') is True,'Pedido de autorização inválido.')
        notices={
            'pt':'Criar backup em modo só de leitura. O cartão será desmontado e lido na íntegra.',
            'en':'Create a read-only backup. The card will be unmounted and read in full.',
            'es':'Crear una copia de seguridad de solo lectura. Se desmontará y leerá toda la tarjeta.',
            'fr':'Créer une sauvegarde en lecture seule. La carte sera démontée et lue en entier.',
            'de':'Schreibgeschütztes Backup erstellen. Die Karte wird ausgehängt und vollständig gelesen.',
            'it':'Crea un backup in sola lettura. La scheda verrà smontata e letta per intero.',
            'ja':'読み取り専用でバックアップを作成します。カードのマウントを解除し、全領域を読み取ります。',
            'hr':'Izradi sigurnosnu kopiju samo čitanjem. Kartica će se odmontirati i pročitati u cijelosti.',
            'nl':'Maak een reservekopie met alleen leestoegang. De kaart wordt ontkoppeld en volledig gelezen.',
            'fi':'Luo varmuuskopio vain luku -tilassa. Kortin liitos poistetaan ja kortti luetaan kokonaan.',
            'el':'Δημιουργία αντιγράφου με πρόσβαση μόνο για ανάγνωση. Η κάρτα θα αποπροσαρτηθεί και θα διαβαστεί ολόκληρη.',
            'ko':'읽기 전용으로 백업합니다. 카드의 마운트를 해제하고 전체 내용을 읽습니다.',
            'nb':'Opprett en sikkerhetskopi med kun lesetilgang. Kortet deaktiveres og leses i sin helhet.',
            'sv':'Skapa en säkerhetskopia med enbart läsåtkomst. Kortet avmonteras och läses i sin helhet.'}
        prompt='MiSTer SDCard Studio · '+targets+'\n'+notices.get(language,notices['en'])
    if purpose=='format':
        require(len(items)==1 and not items[0][0].get('readOnly'),'Pedido de autorização inválido.')
    if purpose=='access':
        require(len(items)==1 and not items[0][0].get('readOnly'),'Pedido de autorização inválido.')
        notices={
            'pt':'Testar o acesso ao primeiro setor. Apenas leitura, sem desmontar nem gravar.',
            'en':'Test access to the first sector. Read only, without unmounting or writing.',
            'es':'Comprobar el acceso al primer sector. Solo lectura, sin desmontar ni escribir.',
            'fr':'Tester l’accès au premier secteur. Lecture seule, sans démontage ni écriture.',
            'de':'Zugriff auf den ersten Sektor testen. Nur lesen, ohne Aushängen oder Schreiben.',
            'it':'Verifica l’accesso al primo settore. Solo lettura, senza smontare la scheda né scriverci.',
            'ja':'最初のセクタへの読み取りアクセスをテストします。マウント解除や書き込みは行いません。',
            'hr':'Provjeri pristup prvom sektoru. Samo čitanje, bez odmontiranja ili pisanja.',
            'nl':'Test de toegang tot de eerste sector. Alleen lezen, zonder te ontkoppelen of te schrijven.',
            'fi':'Testaa ensimmäisen sektorin lukuoikeus. Korttia ei irroteta eikä sille kirjoiteta.',
            'el':'Έλεγχος πρόσβασης στον πρώτο τομέα. Μόνο ανάγνωση, χωρίς αποπροσάρτηση ή εγγραφή.',
            'ko':'첫 번째 섹터의 읽기 권한을 확인합니다. 마운트를 해제하거나 데이터를 쓰지 않습니다.',
            'nb':'Test tilgang til første sektor. Bare lesing, uten deaktivering eller skriving.',
            'sv':'Testa åtkomst till första sektorn. Endast läsning, utan avmontering eller skrivning.'}
        prompt='MiSTer SDCard Studio · '+targets+'\n'+notices.get(language,notices['en'])
    if purpose not in ('access','backup'):
        erase,verification=options
        warnings={
            'pt':('Formatação rápida. Os dados serão apagados, mas podem restar dados nos setores livres.',
                  'Formatação completa. Todos os dados serão apagados.', 'Apagar o cartão e criar apenas MISTER_SD (exFAT).',
                  'Gravar imagem de disco.', 'Instalar a MiSTer.', 'Verificar zeros e destino.', 'Verificar o destino.', 'Sem verificação do destino.'),
            'en':('Quick Format. Data will be erased, but unused sectors may retain data.',
                  'Full format. All data will be erased.', 'Erase the card and create only MISTER_SD (exFAT).',
                  'Write disk image.', 'Install MiSTer.', 'Verify zeros and target.', 'Verify target.', 'No target verification.'),
            'es':('Formato rápido. Se borrarán los datos, pero los sectores libres pueden conservar información.',
                  'Formato completo. Se borrarán todos los datos.', 'Borrar la tarjeta y crear solo MISTER_SD (exFAT).',
                  'Grabar imagen de disco.', 'Instalar MiSTer.', 'Verificar ceros y destino.', 'Verificar destino.', 'Sin verificación del destino.'),
            'fr':('Formatage rapide. Les données seront effacées, mais des données peuvent subsister dans les secteurs libres.',
                  'Formatage complet. Toutes les données seront effacées.', 'Effacer la carte et créer uniquement MISTER_SD (exFAT).',
                  'Écrire l’image disque.', 'Installer MiSTer.', 'Vérifier les zéros et la destination.', 'Vérifier la destination.', 'Sans vérification de la destination.'),
            'de':('Quick Format. Daten werden gelöscht, können aber in freien Sektoren verbleiben.',
                  'Vollständige Formatierung. Alle Daten werden gelöscht.', 'Karte löschen und nur MISTER_SD (exFAT) erstellen.',
                  'Festplattenimage schreiben.', 'MiSTer installieren.', 'Nullen und Ziel prüfen.', 'Ziel prüfen.', 'Keine Zielprüfung.'),
            'it':('Quick Format. I dati verranno cancellati, ma ne potrebbero restare nei settori liberi.',
                  'Formattazione completa. Tutti i dati verranno cancellati.', 'Cancella la scheda e crea solo MISTER_SD (exFAT).',
                  'Scrivi immagine disco.', 'Installa MiSTer.', 'Verifica gli zeri e la destinazione.', 'Verifica la destinazione.', 'Nessuna verifica della destinazione.'),
            'ja':('Quick Format。データは消去されますが、未使用セクタに残る場合があります。',
                  '完全フォーマット。すべてのデータを消去します。', 'カードを消去し、MISTER_SD（exFAT）のみを作成します。',
                  'ディスクイメージを書き込みます。', 'MiSTerをインストールします。', 'ゼロと書き込み先を検証します。', '書き込み先を検証します。', '書き込み先を検証しません。'),
            'hr':('Quick Format. Podaci će se izbrisati, ali mogu ostati u slobodnim sektorima.',
                  'Potpuno formatiranje. Svi će se podaci izbrisati.', 'Izbriši karticu i izradi samo MISTER_SD (exFAT).',
                  'Zapiši sliku diska.', 'Instaliraj MiSTer.', 'Provjeri nule i odredište.', 'Provjeri odredište.', 'Bez provjere odredišta.'),
            'nl':('Quick Format. Gegevens worden gewist, maar kunnen in vrije sectoren achterblijven.',
                  'Volledig formatteren. Alle gegevens worden gewist.', 'Wis de kaart en maak alleen MISTER_SD (exFAT) aan.',
                  'Schrijf schijfkopie.', 'Installeer MiSTer.', 'Controleer nullen en doel.', 'Controleer doel.', 'Geen doelcontrole.'),
            'fi':('Quick Format. Tiedot poistetaan, mutta vapaisiin sektoreihin voi jäädä tietoja.',
                  'Täysi alustus. Kaikki tiedot poistetaan.', 'Tyhjennä kortti ja luo vain MISTER_SD (exFAT).',
                  'Kirjoita levytiedosto.', 'Asenna MiSTer.', 'Tarkista nollat ja kohde.', 'Tarkista kohde.', 'Kohdetta ei tarkisteta.'),
            'el':('Quick Format. Τα δεδομένα θα διαγραφούν, αλλά ίσως παραμείνουν σε ελεύθερους τομείς.',
                  'Πλήρης διαμόρφωση. Όλα τα δεδομένα θα διαγραφούν.', 'Διαγραφή κάρτας και δημιουργία μόνο του MISTER_SD (exFAT).',
                  'Εγγραφή ειδώλου δίσκου.', 'Εγκατάσταση MiSTer.', 'Έλεγχος μηδενικών και προορισμού.', 'Έλεγχος προορισμού.', 'Χωρίς έλεγχο προορισμού.'),
            'ko':('Quick Format. 데이터가 지워지지만 사용하지 않는 섹터에 일부 남을 수 있습니다.',
                  '전체 포맷. 모든 데이터가 지워집니다.', '카드를 지우고 MISTER_SD(exFAT)만 생성합니다.',
                  '디스크 이미지를 씁니다.', 'MiSTer를 설치합니다.', '0과 대상을 검증합니다.', '대상을 검증합니다.', '대상을 검증하지 않습니다.'),
            'nb':('Quick Format. Data slettes, men kan bli igjen i ledige sektorer.',
                  'Full formatering. Alle data slettes.', 'Slett kortet og opprett kun MISTER_SD (exFAT).',
                  'Skriv diskfil.', 'Installer MiSTer.', 'Verifiser nuller og mål.', 'Verifiser mål.', 'Ingen verifisering av målet.'),
            'sv':('Quick Format. Data raderas men kan finnas kvar i lediga sektorer.',
                  'Fullständig formatering. Alla data raderas.', 'Radera kortet och skapa bara MISTER_SD (exFAT).',
                  'Skriv skivavbild.', 'Installera MiSTer.', 'Verifiera nollor och mål.', 'Verifiera målet.', 'Ingen verifiering av målet.')}
        words=warnings.get(language,warnings['en'])
        intent=words[{'format':2,'image':3,'mister':4}[purpose]]
        check=words[7 if verification=='off' else 5 if options==_DEFAULT_OPTIONS else 6]
        prompt='MiSTer SDCard Studio · '+intent+'\n'+targets+'\n'+words[0 if erase=='quick' else 1]+' '+check
    return prompt


def _authorization_rights(disks,purpose):
    require(purpose in ('access','backup','mister','image','format') and 1<=len(disks)<=8 and
            all(isinstance(d,str) and re.fullmatch(r'disk[1-9][0-9]*',d) for d in disks)
            and len(set(disks))==len(disks) and (len(disks)==1 or purpose in ('image','mister')),
            'Pedido de autorização inválido.')
    modes=('readonly',) if purpose in ('access','backup') else ('readwrite','readonly')
    return [('sys.openfile.'+mode+'./dev/r'+disk).encode('ascii') for disk in disks for mode in modes]


@contextlib.contextmanager
def _mac_authorization(disks,purpose,prompt):
    """Pede direitos de abertura por dispositivo. Nunca executa o motor como administrador."""
    import ctypes as c
    names=_authorization_rights(disks,purpose)
    require(sys.platform=='darwin' and os.geteuid()!=0,'É necessária autorização local do macOS.')
    class Item(c.Structure):
        _fields_=[('name',c.c_char_p),('length',c.c_size_t),('value',c.c_void_p),('flags',c.c_uint32)]
    class Items(c.Structure):
        _fields_=[('count',c.c_uint32),('items',c.POINTER(Item))]
    security=c.CDLL('/System/Library/Frameworks/Security.framework/Security')
    security.AuthorizationCreate.argtypes=[c.POINTER(Items),c.POINTER(Items),c.c_uint32,c.POINTER(c.c_void_p)]
    security.AuthorizationMakeExternalForm.argtypes=[c.c_void_p,c.c_void_p]
    security.AuthorizationFree.argtypes=[c.c_void_p,c.c_uint32]
    for fn in (security.AuthorizationCreate,security.AuthorizationMakeExternalForm,security.AuthorizationFree):
        fn.restype=c.c_int32
    values=(Item*len(names))(*(Item(k,0,None,0) for k in names))
    rights=Items(len(names),values)
    text=c.create_string_buffer(prompt.encode('utf-8'))
    note=Item(b'prompt',len(text.value),c.cast(text,c.c_void_p),0)
    environment=Items(1,c.pointer(note))
    ref=c.c_void_p()
    external=(c.c_ubyte*32)()
    # InteractionAllowed | ExtendRights | PreAuthorize. Authorization.h
    result=security.AuthorizationCreate(c.byref(rights),c.byref(environment),1|2|16,c.byref(ref))
    try:
        if result==-60006:
            raise ValueError('Autorização cancelada. Nenhum cartão foi alterado.')
        require(result==0 and ref.value,'Falta a autorização do sistema.')
        require(security.AuthorizationMakeExternalForm(ref,c.byref(external))==0,'Falta a autorização do sistema.')
        yield bytes(external)
    finally:
        c.memset(c.byref(external),0,32)
        if ref.value:
            security.AuthorizationFree(ref,8)  # kAuthorizationFlagDestroyRights


def _open_card_fd(card,writable):
    grant=getattr(_streaming,'grant',None)
    require(isinstance(grant,tuple) and len(grant)==4 and type(writable) is bool,'Falta a autorização do sistema.')
    disk,identity,purpose,external=grant
    require(purpose in ('access','backup','image','mister','format') and card['disk']==disk and
            identity==token(card) and (not writable or (purpose in ('image','mister','format') and not card.get('readOnly'))),
            'Pedido de autorização inválido.')
    return _authopen_fd(disk,writable,external)


def _local_member(sock,disk,identity,purpose,external,options=_DEFAULT_OPTIONS):
    # Um canal anónimo por cartão, sem socket no sistema de ficheiros nem servidor privilegiado.
    _streaming.purpose=purpose
    _streaming.options=options
    _streaming.ack=True
    _streaming.grant=(disk,identity,purpose,external)
    try:
        with sock:
            try:
                sock.settimeout(21600)
                with sock.makefile('rb') as stream:
                    if purpose=='access':
                        _access_helper(sock,stream,identity,disk)
                    elif purpose=='backup':
                        backup_helper(sock,stream,identity,disk)
                    else:
                        _helper_run(sock,stream,identity,disk)
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as exc:
                with contextlib.suppress(OSError):
                    _send(sock,error=str(exc)[:600])
    finally:
        _streaming.grant=None
        _streaming.ack=False
        _streaming.purpose=None
        _streaming.options=_DEFAULT_OPTIONS


@contextlib.contextmanager
def authorize_batch(items,notify,abort,purpose='mister',options=_DEFAULT_OPTIONS):
    import secrets
    items=list(items)
    jobs=[[card['disk'],token(card),secrets.token_hex(24)] for card,cid in items]
    _batch_validate(jobs)
    disks=[job[0] for job in jobs]
    _authorization_rights(disks,purpose)
    prompt=_batch_prompt(items,purpose,options)
    select_device=select_backup if purpose=='backup' else select
    def verify():
        for card,cid in items:
            require(not abort(),'Autorização cancelada. Nenhum cartão foi alterado.')
            require(select_device(card['disk'],cid)[0]==card,'O cartão ou o leitor mudou antes da autorização.')
    verify()
    notify('A aguardar autorização',-1,'Confirma a leitura do cartão no macOS.' if purpose in ('backup','access') else 'Confirma os destinos no pedido do macOS.')
    require(not abort(),'Autorização cancelada. Nenhum cartão foi alterado.')
    with _mac_authorization(disks,purpose,prompt) as external:
        verify()
        sessions={}
        threads=[]
        try:
            with contextlib.ExitStack() as stack:
                for disk,identity,_ in jobs:
                    peer,local=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
                    stack.enter_context(peer)
                    try:
                        peer.settimeout(21600)
                        sessions[disk]=(peer,stack.enter_context(peer.makefile('rb')))
                        worker=threading.Thread(target=_local_member,args=(local,disk,identity,purpose,external,options),daemon=True)
                        worker.start()
                        threads.append(worker)
                    except BaseException:
                        local.close()
                        raise
                require(not abort(),'Autorização cancelada. Nenhum cartão foi alterado.')
                notify('Autorização confirmada',.01,'Acesso ao cartão só para leitura.' if purpose in ('backup','access') else 'Acesso limitado aos destinos confirmados nesta operação.')
                yield sessions
        finally:
            for worker in threads:
                worker.join()


@contextlib.contextmanager
def authorize(card,cid):
    with authorize_batch([(card,cid)],report,lambda:False) as sessions:
        _streaming.ack=True
        try: yield sessions[card['disk']]
        finally: _streaming.ack=False

def _flash_limits(card,length,digest):
    require(type(length) is int and length>0 and length%512==0 and length<=card['size'],
            'A imagem tem de caber no cartão e estar alinhada a setores de 512 bytes.')
    require(isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest),'SHA-256 da imagem inválido.')

def _prepare_surface(card,cid,session,command,boot=None):
    disk=card['disk']
    peer,stream=session
    selected=select(disk,cid)
    if command=={'task':'format'}:
        require(selected[0]==card,'O dispositivo mudou.')
    options=_current_options()
    quick=options[0]=='quick'
    report('A confirmar o acesso',.11,'A testar o leitor antes da formatação rápida.' if quick else
           'A testar o leitor antes da formatação completa.')
    checkpoint()
    _v3_unmount_original(card,cid,initial=True)
    try:
        _ensure_dismounted(card)
        _send(peer,**_probe_command(options))
        require(_receive(stream)=={'ok':'probe'},'Não foi possível confirmar o acesso ao cartão.')
        _ensure_dismounted(card)
        checkpoint()
        report('Leitura autorizada',.11,'Primeiro setor lido. Nenhum dado foi gravado.')
    except Exception:
        # Apenas antes de qualquer escrita. Voltar a montar o cartão original.
        with contextlib.suppress(Exception):
            same(card)
            launch(DU,'mountDisk',disk)
        raise
    if getattr(_streaming,'job',None) and (not quick or command['task']=='image'):
        _streaming.job.touched=True
    _send(peer,**command)
    if boot is not None:
        peer.sendall(boot)
    while True:
        event=_receive(stream)
        if event.get('ok')=='surface': break
        detail=event['detail']
        rate=re.search(r'([0-9]+[.,][0-9]+) MB/s',detail)
        eta=re.search(r'cerca de (?:(\d+) min )?(\d+) s',detail)
        emit('progress',phase=event['phase'],fraction=event['fraction'],detail=detail,
             speed=float(rate[1].replace(',','.'))*1e6 if rate else None,
             eta=int(eta[1] or 0)*60+int(eta[2]) if eta else None)
        checkpoint()
        if getattr(_streaming,'ack',False): _send(peer,task='continue')
    checkpoint()
    if quick and command['task']!='image':
        same(card)
    else:
        _ensure_dismounted(card)

def _before_partition(card,cid):
    checkpoint()
    if _current_options()[0]=='quick':
        # A tabela original continua intacta até ao partitionDisk. O macOS
        # pode voltar a montá-la ao libertar o descritor usado no teste.
        _v3_unmount_original(card,cid)
    else:
        _ensure_dismounted(card)
    checkpoint()
    if getattr(_streaming,'job',None): _streaming.job.touched=True

def _protect_format_source(source,volumes):
    # Esta seleção serve apenas de proteção local. Nunca é enviada ao auxiliar.
    if source is None:
        return
    try:
        source.resolve(strict=True)
    except (FileNotFoundError,NotADirectoryError):
        # Uma origem já removida não impede a formatação de outro cartão.
        # Verificar também os antecessores em caso de ligações simbólicas.
        real=source.resolve(strict=False)
        for item in volumes:
            if item.get('MountPoint'):
                mount=Path(item['MountPoint']).resolve()
                require(real!=mount and mount not in real.parents,
                        'A origem e o destino não podem estar no mesmo cartão.')
        return
    check_source_location(source,volumes)


def _formatted_volume(card,expected=None,*,allow_mount=True):
    disk=card['disk']
    current,row,volumes=snapshot(disk)
    require(current==card and row['disk']==disk,'O dispositivo mudou.')
    require(len(volumes)==2 and volumes[1].get('DeviceIdentifier')==disk+'s1'
            and info(disk).get('Content')=='FDisk_partition_scheme',
            'O Mac criou partições diferentes das esperadas.')
    part=volumes[1]
    offset=part.get('PartitionMapPartitionOffset',0)
    size=part.get('Size',0)
    uuid=part.get('VolumeUUID')
    require(uuid and part.get('VolumeName')=='MISTER_SD' and part.get('FilesystemType')=='exfat'
            and 512<=offset and offset%512==0 and card['size']-64*MIB<size<=card['size']-offset,
            'Não foi possível confirmar a partição de dados.')
    volume=uuid,offset,size
    require(expected is None or volume==expected,'O dispositivo mudou.')
    if not part.get('MountPoint') and allow_mount:
        # Se o macOS não o remontou, montar apenas este volume já identificado.
        checkpoint()
        same(card)
        launch(DU,'mount',disk+'s1')
        return _formatted_volume(card,volume,allow_mount=False)
    point=Path(part.get('MountPoint') or '/')
    require(point.parent==Path('/Volumes') and point.resolve()==point
            and info(point).get('DeviceIdentifier')==disk+'s1',
            'Não foi possível confirmar a partição de dados.')
    same(card)
    return volume,row['id']


def _verify_formatted_volume(card,volume):
    part=card['disk']+'s1'
    checkpoint()
    same(card)
    try:
        launch(DU,'verifyVolume',part)
    except _VolumeBusy:
        # Finder may briefly hold the newly mounted volume. Never repeat the
        # erase, force an unmount, repair, or retry any other verification error.
        report('A verificar o volume exFAT',.96,'Volume ocupado (-69673). A repetir apenas a verificação.')
        checkpoint()
        job=getattr(_streaming,'job',None)
        if job is not None: job.stop.wait(1.5)
        else: time.sleep(1.5)
        checkpoint()
        _formatted_volume(card,volume,allow_mount=False)
        checkpoint()
        launch(DU,'verifyVolume',part)

def _format_card(card,cid,session):
    disk=card['disk']
    _prepare_surface(card,cid,session,{'task':'format'})
    report('A criar o volume exFAT',.93,'MISTER_SD · exFAT')
    with _table_lock:
        _before_partition(card,cid)
        launch(DU,'partitionDisk',disk,'MBR','ExFAT','MISTER_SD','R')
    checkpoint()
    volume,_=_formatted_volume(card)
    verify=_current_options()[1]!='off'
    if verify:
        report('A verificar o volume exFAT',.96,'MISTER_SD · exFAT')
        _verify_formatted_volume(card,volume)
    else:
        report('A sincronizar',.96,'Sem verificação do destino.')
    checkpoint()
    launch('/bin/sync')
    checkpoint()
    report('A confirmar a montagem',.995,'MISTER_SD · exFAT')
    _,mounted_id=_formatted_volume(card,volume)
    checkpoint()
    emit('done',phase='Cartão formatado e montado',fraction=1,bytes=0,mountedID=mounted_id,
         detail='MISTER_SD · exFAT · Sem instalação MiSTer. · '+
                ('' if verify else 'Sem verificação do destino. · ')+'Usa Ejetar ou o Finder antes de retirar o cartão.')


def install_boot(card,cid,image,session,raw=None):
    disk=card['disk']
    peer,stream=session
    if raw is not None:
        path,length,digest=raw
        _flash_limits(card,length,digest)
        _prepare_surface(card,cid,session,{'task':'image','length':length,'digest':digest})
    else:
        require(len(image)==515141 and hashlib.sha256(image).hexdigest()==_ms_boot_sha,'Arranque inválido.')
        _prepare_surface(card,cid,session,{'task':'full'},image)
    if raw is not None:
        report('A gravar a imagem',.51,'A manter as partições e o arranque originais.')
        verify=flash_sender(peer,stream,path,length,digest)
        checkpoint()
        report('A ejetar o cartão',.995,'Imagem confirmada por releitura · SHA-256 '+digest
               if verify else 'Sem verificação do destino.')
        # Ao fechar a imagem verificada, o macOS pode reconhecer e montar o volume.
        # O eject normal pede ao sistema para o desmontar. Nunca forçar.
        same(card)
        checkpoint()
        launch(DU,'eject',disk)
        emit('done',phase='Imagem verificada e ejetada' if verify else 'Imagem gravada e cartão ejetado',
             fraction=1,bytes=length,readback=verify,detail=csize(length)+' · '+
             ('SHA-256 '+digest if verify else 'Sem verificação do destino.')+' · Já podes retirar o cartão.')
        return None
    report('A criar partições',.49,'Formatação completa confirmada por releitura. A preparar o exFAT.'
           if _current_options()==_DEFAULT_OPTIONS else 'A preparar o exFAT.')
    with _table_lock:
        _before_partition(card,cid)
        launch(DU,'partitionDisk',disk,'MBR','ExFAT','MiSTer_Data','R','ExFAT','UBOOT','8MiB')
    same(card)
    p,q=partition(card,'s1'),partition(card,'s2')
    require(p.get('VolumeName')=='MiSTer_Data' and p.get('FilesystemType')=='exfat'
            and p.get('Size',0)>card['size']-64*MIB and q.get('VolumeName')=='UBOOT'
            and q.get('FilesystemType')=='exfat' and len(image)<=q['Size']<=20*MIB,
            'O Mac criou partições diferentes das esperadas.')
    uuid=p.get('VolumeUUID')
    require(uuid,'A partição exFAT não tem identificação.')
    report('A instalar o U-Boot',.50,'A confirmar as posições físicas e a tabela MBR.')
    launch(DU,'unmountDisk',disk)
    _ensure_dismounted(card)
    for s,prev in [('s1',p),('s2',q)]:
        actual=partition(card,s)
        require(not actual.get('MountPoint') and geometry(actual)==geometry(prev),'Partição ocupada ou alterada.')
    checkpoint()
    _send(peer,task='boot')
    require(_receive(stream)=={'ok':'boot'},'O arranque não foi confirmado.')
    same(card)
    if not partition(card,'s1').get('MountPoint'): launch(DU,'mount',disk+'s1')
    mount_data(card,uuid)
    report('Arranque verificado',.51,'MBR 0xA2 e U-Boot confirmados por releitura.')
    return uuid


@contextlib.contextmanager
def anchor(root,guard):
    """Mantém o volume aberto enquanto confirma o ponto de montagem, sem mudar o cwd."""
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        def check():
            guard()
            require(os.path.samestat(os.fstat(fd),os.stat(root,follow_symlinks=False)),
                    'O ponto de montagem mudou. Operação interrompida.')
        check()
        try:
            yield fd
        finally:
            check()
    finally:
        os.close(fd)


@contextlib.contextmanager
def _parent_at(root,rel):
    # O_NOFOLLOW no último elemento não protege as pastas intermédias.
    # Abrir cada componente a partir do anterior mantém o acesso no volume previsto.
    pieces=rel.split('/')
    require(all(name not in ('','.','..') for name in pieces),'Caminho inseguro — '+rel)
    device=os.fstat(root).st_dev
    fd=root
    try:
        for name in pieces[:-1]:
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            if fd!=root: os.close(fd)
            fd=child
            require(os.fstat(fd).st_dev==device,'Pasta noutro volume — '+rel)
        yield fd,pieces[-1],device
    finally:
        if fd!=root: os.close(fd)


@contextlib.contextmanager
def _file_at(root,rel,write=False):
    flags=os.O_NOFOLLOW|os.O_NONBLOCK
    flags|=(os.O_WRONLY|os.O_CREAT|os.O_EXCL) if write else os.O_RDONLY
    with _parent_at(root,rel) as (parent,name,device):
        fd=os.open(name,flags,0o644,dir_fd=parent)
    try:
        st=os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_dev==device,'Ficheiro inválido — '+rel)
        stream=os.fdopen(fd,'wb' if write else 'rb')
    except BaseException:
        os.close(fd)
        raise
    with stream:
        yield stream


# Per-build hashes are populated in a temporary build tree, after compiling and
# signing the library. They are themselves covered by the existing EngineSeal.
_NATIVE_ADAPTER_SHA = ""
_NATIVE_LIBRARY_SHA = ""
_native_backend = None
_native_problem = ""


def _verified_native_bytes(path, expected, limit):
    require(re.fullmatch('[0-9a-f]{64}',expected or '') is not None,'Native seal missing')
    with _ms_open(path) as stream:
        data=stream.read(limit+1)
    require(len(data)<=limit and hashlib.sha256(data).hexdigest()==expected,'Native seal mismatch')
    return data


def _load_native(root, adapter_sha, library_sha):
    import platform, types
    require(sys.platform=='darwin' and platform.machine()=='arm64','Native ARM64 unavailable')
    adapter_bytes=_verified_native_bytes(root/'native_transfer.py',adapter_sha,256*1024)
    library_bytes=_verified_native_bytes(root/'StudioNativeTransfer.dylib',library_sha,8*1024*1024)
    private=tempfile.TemporaryDirectory(prefix='mister-native-')
    try:
        # Load the exact verified bytes from a private directory, not the original path.
        binary=Path(private.name)/'StudioNativeTransfer.dylib'
        with binary.open('xb') as f: f.write(library_bytes)
        os.chmod(binary,0o500)
        adapter=types.ModuleType('studio_native_core')
        exec(compile(adapter_bytes,'studio_native_core','exec'),adapter.__dict__)
        fn=adapter.load_library(binary)
        return adapter,fn,private
    except BaseException:
        private.cleanup()
        raise


def _setup_native():
    global _native_backend,_native_problem
    if not (_NATIVE_ADAPTER_SHA and _NATIVE_LIBRARY_SHA): return False
    try:
        _native_backend=_load_native(Path(__file__).resolve().parent/'NativeRuntime',_NATIVE_ADAPTER_SHA,_NATIVE_LIBRARY_SHA)
        return True
    except Exception as exc:
        _native_backend=None
        _native_problem=type(exc).__name__
        return False


def _native_eligible(manifest,total):
    return len(manifest)>=2000 and 0<=total<=len(manifest)*(512*1024)


def transfer(source,dest,manifest,dirs,total,verify,guard):
    if _native_backend is not None and _native_eligible(manifest,total):
        module,fn,_keepalive=_native_backend
        # Never retry in Python after starting a native copy. Errors propagate
        # to the same guarded caller, cleanup and completion path as before.
        return module.transfer(sys.modules[__name__],fn,source,dest,manifest,dirs,total,verify,guard)
    start=last=time.monotonic()
    done=0
    stage='A verificar o cartão' if verify else 'A copiar a MiSTer'
    # Reserve the readback range even if the operator enables it late in the copy.
    low,scale=(.79,.185) if verify else (.51,.27)
    checkpoint()
    origin=contextlib.nullcontext() if verify else anchor(source,lambda:None)
    with origin as src,anchor(dest,guard) as dst:
        if not verify:
            require(not os.path.samestat(os.fstat(src),os.fstat(dst)),'A origem coincide com o destino.')
            require(all(x.casefold() in _ms_ignore or x.startswith('._') for x in os.listdir(dst)),
                    'A nova partição contém ficheiros inesperados.')
            space=os.fstatvfs(dst) if hasattr(os,'fstatvfs') else os.statvfs(dest)
            require(space.f_bavail*(space.f_frsize or space.f_bsize)>total,'Espaço insuficiente na nova partição.')
        for idx,sub in enumerate(dirs,1):
            checkpoint()
            if verify and _readback_stopped(): return False
            if idx%50==1 and time.monotonic()-last>=1:
                report('A verificar pastas' if verify else 'A criar pastas',low,number(idx)+' de '+number(len(dirs))+' pastas')
                last=time.monotonic()
            with _parent_at(dst,sub) as (parent,name,device):
                if not verify: os.mkdir(name,dir_fd=parent)
                st=os.stat(name,dir_fd=parent,follow_symlinks=False)
                require(stat.S_ISDIR(st.st_mode) and st.st_dev==device,'Pasta inválida — '+sub)
        report(stage,low,number(len(manifest))+' ficheiros')
        def progress(ix,now):
            elapsed=max(.001,now-start)
            speed=done/elapsed
            eta=max(0,total-done)/speed if speed else 0.0
            detail=f'{number(ix)} de {number(len(manifest))} ficheiros · '+_throughput(done,total,elapsed)
            emit('progress',phase=stage,fraction=low+scale*min(1,done/max(1,total)),
                 detail=detail,speed=speed,eta=eta)
        for ix,(rel,sha) in enumerate(manifest.items(),1):
            checkpoint()
            if verify and _readback_stopped(): return False
            h=hashlib.sha256()
            file_start=done
            output=contextlib.nullcontext() if verify else _file_at(dst,rel,write=True)
            with _file_at(dst if verify else src,rel) as f,output as out:
                for block in iter(lambda:f.read(_ms_chunk),b''):
                    checkpoint()
                    if out is not None: require(out.write(block)==len(block),'Escrita incompleta — '+rel)
                    h.update(block)
                    done+=len(block)
                    if verify and _readback_stopped():
                        # A stop during the final read must not hide a known
                        # mismatch. Never compare the hash of a partial file.
                        size=os.fstat(f.fileno()).st_size
                        require(done-file_start<=size,'SHA-256 divergente — '+rel)
                        if done-file_start==size:
                            require(h.hexdigest()==sha,'SHA-256 divergente — '+rel)
                        return False
                    now=time.monotonic()
                    if now-last>1:
                        progress(ix,now)
                        last=now
            require(h.hexdigest()==sha,'SHA-256 divergente — '+rel)
        require(done==total,'O tamanho total não coincide com a cópia verificada.')
        checkpoint()
        progress(len(manifest),time.monotonic())
        return True


def install(card,uuid,root,manifest,dirs,total):
    disk=card['disk']
    def target():
        path=mount_data(card,uuid)
        def guard():
            require(mount_data(card,uuid)==path,'O cartão mudou de ponto de montagem.')
        return path,guard
    checkpoint()
    path,guard=target()
    _readback_begin()
    transfer(root,path,manifest,dirs,total,False,guard)
    checkpoint()
    report('A sincronizar',.78,csize(total))
    launch('/bin/sync')
    guard()
    checkpoint()
    verify=_readback_enter()
    if verify:
        report('A sincronizar',.78,'A desmontar e voltar a montar para confirmar o conteúdo.')
        checkpoint()
        verify=not _readback_stopped()
    if verify:
        launch(DU,'unmount',disk+'s1')
        same(card)
        launch(DU,'mount',disk+'s1')
        # O macOS pode mudar o sufixo em /Volumes/MiSTer_Data após a remontagem.
        path,guard=target()
        verify=transfer(root,path,manifest,dirs,total,True,guard)
        checkpoint()
    verify=_readback_close(verify)
    checkpoint()
    def cleanup_report(stage,fraction,detail):
        if fraction==0: report(stage,.98,detail)
    protected=set(manifest).union(dirs)
    removed=clean_card(path,protected,guard,cleanup_report)
    report('Limpeza concluída',.99,number(removed)+' ficheiros de metadados removidos.')
    if removed: launch('/bin/sync')
    checkpoint()
    if v3_hold_prepared(card,uuid,_readback_job(),verify,total,len(manifest),removed,guard): return
    report('A ejetar o cartão',.995,'Todos os ficheiros passaram na verificação SHA-256.'
           if verify else 'Sem verificação do destino.')
    guard()
    checkpoint()
    launch(DU,'eject',disk)
    summary=' ficheiros verificados · ' if verify else ' ficheiros copiados · Sem verificação do destino. · '
    emit('done',phase='Cartão preparado e ejetado',fraction=1,bytes=total,readback=verify,
         detail=number(len(manifest))+summary+csize(total)+' · '+number(removed)+' metadados removidos. Já podes retirar o cartão.')


def perform(op,disk,cid,source,approved=None):
    source=Path(source).absolute()
    card,row,volumes=select(disk,cid)
    check_source_location(source,volumes)
    def meter(phase,fraction,detail):
        base,span={'A validar o arquivo':(0,.15),'A extrair a cópia':(.15,.35),
                   'A analisar a origem':(.50,0),'A verificar os ficheiros':(.50,.49),
                   'Origem verificada':(.99,0)}.get(phase,(0,.99))
        if source.is_dir(): base,span=(0,.99)
        v=base+span*fraction
        report(phase,(.01+.09*v) if op=='write' else v,detail)
    require(op=='validate' or (op=='write' and (approved=='start' or
            re.fullmatch('[0-9a-f]{64}',approved or ''))),'A seleção mudou. Confirma novamente.')
    session=authorize(card,cid) if op=='write' else contextlib.nullcontext()
    with tempfile.TemporaryDirectory(prefix='mister-origin-') as tmp:
        with session as access:
            root,manifest,dirs,total,fp=prepare_source(source,Path(tmp),meter)
            validate_space(card['size'],root,manifest,dirs)
            select(disk,cid)
            proof=token([cid,str(source),fp])
            msg=f'{number(len(manifest))} ficheiros · {csize(total)} · '+row['label']+' · '+row['capacity']
            if op=='validate':
                emit('verified',phase='Cópia verificada · cartão intacto',detail=msg,receipt=proof,fraction=1)
                return
            require(approved=='start' or proof==approved,'A cópia ou o cartão mudou. Volta a verificar.')
            with _ms_open(root/'linux/uboot.img') as f: image=f.read(515142)
            uuid=install_boot(card,cid,image,access)
        install(card,uuid,root,manifest,dirs,total)


# Sessão de produção. Todos os eventos são encaminhados pelo identificador do pedido
# e pela impressão digital completa do cartão, nunca pela posição na grelha.
import threading
import fcntl
from concurrent.futures import ThreadPoolExecutor

_streaming = threading.local()
_event_lock = threading.Lock()
_table_lock = threading.Lock()

def emit(kind, **fields):
    instance = getattr(_streaming, "job", None)
    if instance is not None and "job" not in fields:
        fields.update(job=instance.key, cid=instance.cid)
    with _event_lock:
        print(json.dumps(dict(kind=kind, **fields), ensure_ascii=True), flush=True)

class Cancelled(Exception): pass

def checkpoint():
    job = getattr(_streaming, "job", None)
    if job and job.stop.is_set():
        raise Cancelled()
    watch = getattr(job,'watch_source',None)
    if watch: watch()

def _interrupt_text(exc):
    return (str(exc) or type(exc).__name__)[:800]

def _statmark(p):
    return _mark_tuple(os.stat(p,follow_symlinks=False))

def _mark_tuple(x):
    return (x.st_dev,x.st_ino,x.st_mode,x.st_size,x.st_mtime_ns,x.st_ctime_ns)

def _stamp(source,raw=False):
    stamp = [_statmark(source)]
    if raw:
        return stamp+[_statmark(p) if os.path.lexists(p) else None for p in sorted(image_checksum_paths(source))]
    if not source.is_dir():
        base=source.name
        stem=base[:-7] if base.lower().endswith(".tar.gz") else source.stem
        for name in sorted({stem+".sha256",base+".sha256",source.stem+".sha256"}):
            side=source.with_name(name)
            stamp.append(_statmark(side) if os.path.lexists(side) else None)
    return stamp

class Origin:
    """Uma extração por sessão. Os SHA-256 são sempre conferidos durante a cópia e releitura."""
    def __init__(self):
        self.lock=threading.Lock()
        self.tmp=None
        self.source=None

    def clear(self):
        with self.lock:
            if self.tmp:
                self.tmp.cleanup()
                self.tmp=None
            self.source=None
            self.snapshot=None
            self.marks=None

    def disk_image(self,source,meter):
        with self.lock:
            before=_stamp(source,True)
            if self.source is not None:
                require(self.source==source and self.original==before and self.marks==_statmark(self.snapshot[0]),
                        'O ficheiro de imagem mudou. Liberta a origem e volta a verificar.')
                meter('Imagem em memória',1,csize(self.snapshot[1])+' · SHA-256 '+self.snapshot[2])
                return self.snapshot
            tmp=tempfile.TemporaryDirectory(prefix='mister-imagem-')
            try:
                # A imagem IMG.GZ é validada na íntegra e reaberta por cada leitor.
                # Não é necessário guardar uma imagem de 128 GB temporária no Mac.
                packed=source.name.lower().endswith('.img.gz')
                path,length,digest=prepare_image(source,Path(tmp.name),meter,stream_gzip=packed)
                mark=_statmark(path)
                require(before==_stamp(source,True) and stat.S_ISREG(mark[2]) and (mark[3]==length or (packed and path==source)),
                        'A imagem mudou durante a leitura.')
                self.original=before
                self.marks=mark
                self.tmp=tmp
                self.source=source
                self.snapshot=(path,length,digest)
                return self.snapshot
            except BaseException:
                tmp.cleanup()
                raise

    def get(self,source,meter):
        _ms_source_checkpoint()
        with self.lock:
            _ms_source_checkpoint()
            before=_stamp(source)
            if self.source is not None:
                require(self.source==source and before==self.original,'A origem mudou. Liberta a cópia e volta a verificar.')
                root,manifest,dirs,total,fp=self.snapshot
                root_path=os.fspath(root)
                for rel,mark in self.marks.items():
                    _ms_source_checkpoint()
                    path=os.path.join(root_path,rel) if rel else root_path
                    require(_statmark(path)==mark,'A origem mudou. Liberta a cópia e volta a verificar.')
                _ms_source_checkpoint()
                meter("Origem em memória",1,number(len(manifest))+" ficheiros · "+csize(total))
                return self.snapshot
            tmp=tempfile.TemporaryDirectory(prefix='mister-producao-')
            try:
                initial={}
                result=prepare_source(source,Path(tmp.name),meter,initial)
                root,manifest,dirs,total,fp=result
                root_path=os.fspath(root)
                marks={"":_statmark(root_path)}
                for paths in (dirs, manifest):
                    for p in paths:
                        _ms_source_checkpoint()
                        marks[p]=_statmark(os.path.join(root_path,p))
                require(marks==initial and _stamp(source)==before,'A origem mudou durante a análise.')
                require(all(stat.S_ISREG(marks[k][2]) for k in manifest)
                        and all(stat.S_ISDIR(marks[k][2]) for k in list(dirs)+[""]),
                        'O conteúdo de origem mudou.')
                _ms_source_checkpoint()
                self.original=before
                self.marks=marks
                self.snapshot=result
                self.tmp=tmp
                self.source=source
                return result
            except BaseException:
                tmp.cleanup()
                raise

# Only destination data readback is mutable. The format pass, source checks
# and authorization still use the initial immutable options for this Unit.
def _readback_job():
    unit=getattr(_streaming,'job',None)
    return unit if isinstance(unit,Unit) else None

def _readback_begin():
    unit=_readback_job()
    if unit:
        with unit.readback_lock:
            require(unit.readback_stage is None,'Pedido inválido.')
            unit.readback_event('copy',unit.options[1]!='off')

def _readback_enter():
    unit=_readback_job()
    if not unit: return _current_options()[1]!='off'
    with unit.readback_lock:
        require(unit.readback_stage=='copy','Pedido inválido.')
        unit.readback_event('verify' if unit.readback else 'closed',unit.readback)
        return unit.readback

def _readback_stopped():
    unit=_readback_job()
    if not unit: return False
    with unit.readback_lock:
        return unit.readback_stage=='closed' and not unit.readback

def _readback_close(verified):
    unit=_readback_job()
    if not unit: return bool(verified)
    with unit.readback_lock:
        if unit.readback_stage!='closed':
            require(unit.readback_stage=='verify','Pedido inválido.')
            unit.readback_event('closed',bool(verified))
        return unit.readback


class Unit:
    def __init__(self, batch, payload, options=_DEFAULT_OPTIONS):
        self.options=options
        self.key=batch
        self.disk=payload['disk']
        self.cid=payload['cid']
        self.proof=payload.get('receipt','')
        self.hold_for_update=payload.get('holdForUpdate',False)
        self.stop=threading.Event()
        self.finished=False
        self.touched=False
        self.readback_lock=threading.RLock()
        self.readback_stage=None
        self.readback=False

    def readback_event(self,stage,enabled):
        # Hold readback_lock through publication so late commands cannot reorder events.
        self.readback_stage=stage
        self.readback=enabled
        self.send('readback',phase='',readbackStage=stage,readback=enabled)

    def change_readback(self,enabled):
        with self.readback_lock:
            if self.stop.is_set() or self.finished: return
            if self.readback_stage=='copy':
                self.readback_event('copy',enabled)
            elif self.readback_stage=='verify' and not enabled:
                self.readback_event('closed',False)

    def send(self,kind,**kw):
        if not self.finished:
            emit(kind,job=self.key,cid=self.cid,**kw)

    def fail(self,exc):
        with self.readback_lock:
            self.readback_stage=None
        cancelled=self.stop.is_set() or isinstance(exc,Cancelled) or 'Autorização cancelada' in str(exc)
        if cancelled:
            info='O cartão pode estar incompleto. Volta a prepará-lo antes de o usar.' if self.touched else 'O cartão ficou intacto.'
            self.send('cancelled',phase='Operação cancelada',detail=info)
        else:
            self.send('error',phase='Operação interrompida',detail=_interrupt_text(exc))

@contextlib.contextmanager
def _lock_disk(disk):
    # Impede dois processos desta edição de intervir no mesmo leitor.
    folder=Path.home()/'Library'/'Application Support'/'MiSTer SDCard Studio Production'/'Locks'
    folder.mkdir(parents=True,mode=0o700,exist_ok=True)
    fd=os.open(folder/disk, os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode),'Bloqueio do leitor inválido.')
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise ValueError('Este leitor já está ocupado noutra janela.')
        yield
    finally: os.close(fd)

class Studio:
    def __init__(self):
        self.origin=Origin()
        self.running={}
        self.lock=threading.RLock()
        self.prompt=threading.Lock()
        self.pool=ThreadPoolExecutor(max_workers=10)
        self.source=None
        self.scanning=False
        self.raw=False
        self.variant='mister'
        self.clone_ticket=None
        self.source_job=None

    def start_source(self,p):
        require(set(p) <= {'op','job','source','format','language'},'Pedido inválido.')
        key=p.get('job')
        require(isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9-]{1,64}',key),'Pedido inválido.')
        require(isinstance(p.get('source'),str),'Origem inválida.')
        src=Path(p['source'])
        require(src.is_absolute() and src!=Path('/') and not src.is_symlink(),'Origem inválida.')
        kind=p.get('format','mister')
        language=p.get('language','pt')
        require(kind in ('mister','image','fusion') and language in _LANGUAGES,'Pedido inválido.')
        with self.lock:
            require(not self.running and self.source_job is None and not self.scanning,'Há cartões em preparação.')
            if self.source!=src or self.variant!=kind:
                self.origin.clear()
            self.source=src
            self.variant=kind
            self.raw=kind!='mister'
            self.clone_ticket=None
            stop=threading.Event()
            self.source_job=(key,stop)
        def work():
            _streaming.language=language
            _streaming.source_stop=stop
            # No Unit, disk identifier, lock, authorization or history receipt.
            def check():
                if stop.is_set(): raise Cancelled()
            def meter(phase,frac,detail):
                check()
                base,span={'A validar o arquivo':(0,.15),'A extrair a cópia':(.15,.35),
                           'A analisar a origem':(.50,0),'A verificar os ficheiros':(.50,.49),
                           'Origem verificada':(.99,0),'Origem em memória':(.99,0)}.get(phase,(0,.99))
                if kind!='mister' or src.is_dir(): base,span=(0,.99)
                emit('sourceProgress',job=key,phase=phase,fraction=min(.99,max(0,base+span*frac)),detail=detail)
            outcome='sourceError'; phase='Operação interrompida'; detail=''
            try:
                meter('A verificar a origem',0,src.name)
                if kind!='mister':
                    if kind=='fusion':
                        meter('A conferir o Mr. Fusion',.012,'A validar a versão 2.10 do instalador.')
                        check_fusion_archive(src)
                    root,total,fp=self.origin.disk_image(src,meter)
                    if kind=='fusion': check_fusion_image(root,total,fp)
                    phase='Imagem verificada'; detail=csize(total)+' · SHA-256 '+fp
                else:
                    root,manifest,dirs,total,fp=self.origin.get(src,meter)
                    phase='Origem verificada'; detail=number(len(manifest))+' ficheiros · '+csize(total)
                check()
                outcome='sourceVerified'
            except Exception as exc:
                if stop.is_set() or isinstance(exc,Cancelled):
                    outcome='sourceCancelled'; phase='Operação cancelada'; detail=''
                else:
                    phase='Operação interrompida'; detail=_interrupt_text(exc)
                self.origin.clear()
            finally:
                _streaming.source_stop=None
                with self.lock:
                    if outcome=='sourceVerified' and stop.is_set():
                        self.origin.clear()
                        outcome='sourceCancelled'; phase='Operação cancelada'; detail=''
                    if self.source_job==(key,stop): self.source_job=None
                    emit(outcome,job=key,phase=phase,detail=detail,**({'fraction':1} if outcome=='sourceVerified' else {}))
        try: self.pool.submit(work)
        except BaseException:
            with self.lock: self.source_job=None
            raise

    def scan(self,backup=False,clone=False):
        with self.lock:
            if self.scanning: return
            self.scanning=True
            exclude=list(self.running)
        def work():
            _streaming.discovering=True
            try:
                if clone:
                    sources,targets=clone_cards(exclude)
                    with self.lock:
                        self.scanning=False
                        emit('cloneCards',sources=sources,cards=targets)
                    return
                cards=list_backups(exclude) if backup else list_cards(exclude)
                with self.lock:
                    data=[c for c in cards if c['disk'] not in self.running]
                    self.scanning=False
                    emit('backupCards' if backup else 'cards',cards=data)
            except Exception as e:
                with self.lock:
                    self.scanning=False
                    emit('cloneScanError' if clone else 'backupScanError' if backup else 'scanError',detail=_interrupt_text(e))
            finally:
                _streaming.discovering=False
        self.pool.submit(work)

    def finish(self,unit):
        with self.lock:
            if self.running.get(unit.disk) is unit:
                self.running.pop(unit.disk)
            unit.finished=True

    def start(self,p):
        key=p['job']
        items=p['items']
        write=p['op']=='write'
        require(isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9-]{1,64}',key),'Pedido inválido.')
        require(isinstance(items,list) and 1<=len(items)<=8 and (not write or p.get('approved')=='APAGAR'),
                'É preciso confirmar entre um e oito cartões.')
        require(not write or set(p) <= {'job','op','items','format','approved','source','language'}|_OPTION_KEYS,'Pedido inválido.')
        require(write or not _OPTION_KEYS.intersection(p),'Opções de gravação inválidas.')
        options=_write_options(p)
        units=[Unit(key,row,options) for row in items]
        language=p.get('language','pt')
        require(language in _LANGUAGES,'Idioma inválido.')
        kind=p.get('format','mister')
        require(kind in ('mister','image','fusion'),'Tipo de origem desconhecido.')
        raw=kind!='mister'
        src=Path(p['source'])
        require(src.is_absolute() and str(src)!='/', 'Origem inválida.')
        for j in units:
            require(re.fullmatch('disk[1-9][0-9]*',j.disk) and re.fullmatch('[0-9a-f]{64}',j.cid)
                    and (not j.proof or re.fullmatch('[0-9a-f]{64}',j.proof)),'Identificação inválida.')
        require(len({j.disk for j in units})==len(units)==len({j.cid for j in units}),'Destinos repetidos.')
        with self.lock:
            require(not self.running or (src==self.source and self.variant==kind),'Não é possível mudar a origem durante uma operação.')
            require(len(units)+len(self.running)<=8 and not any(j.disk in self.running for j in units),
                    'Um dos leitores já está em utilização ou o limite de oito foi atingido.')
            if self.source!=src or self.variant!=kind:
                self.origin.clear()
            self.clone_ticket=None
            self.raw=raw
            self.variant=kind
            self.source=src
            self.running.update({j.disk:j for j in units})
            self.pool.submit(self.batch,src,units,write,raw,kind,language)

    def start_clone(self, p):
        write = p['op'] == 'clone'
        required = {'op','job','reader','items','language'}
        if write:
            required.update(('approved','receipt'))
            required.update(_OPTION_KEYS.intersection(p))
        options=_write_options(p)
        require(set(p) == required and isinstance(p['job'],str)
                and re.fullmatch(r'[A-Za-z0-9-]{1,64}',p['job']) and p['language'] in _LANGUAGES
                and isinstance(p['items'],list) and len(p['items']) == 1,'Pedido inválido.')
        source, target = p['reader'], p['items'][0]
        for row in (source,target):
            require(isinstance(row,dict) and set(row)=={'disk','cid'}
                    and isinstance(row['disk'],str) and re.fullmatch(r'disk[1-9][0-9]*',row['disk'])
                    and isinstance(row['cid'],str) and re.fullmatch('[0-9a-f]{64}',row['cid']),
                    'Identificação inválida.')
        require(source['disk'] != target['disk'] and source['cid'] != target['cid'],
                'A origem coincide com o destino.')
        ids = (source['disk'],source['cid'],target['disk'],target['cid'])
        with self.lock:
            require(not self.running,'Há cartões em preparação.')
            ticket = self.clone_ticket
            self.clone_ticket = None
            if write:
                require(p['approved']=='APAGAR' and ticket and ids == ticket[0]
                        and isinstance(p['receipt'],str) and p['receipt']==ticket[1],
                        'Volta a analisar os dois cartões antes de clonar.')
            self.origin.clear()
            self.source = None
            self.variant = 'clone'
            unit = Unit(p['job'],target,options)
            self.running[unit.disk] = unit
            self.pool.submit(self.run_clone,unit,ids,ticket if write else None,p['language'])

    def run_clone(self, unit, ids, prior, language):
        """Só o cartão de destino é entregue ao auxiliar de instalação."""
        import secrets
        _streaming.job = unit
        _streaming.language = language
        _streaming.ack = False
        try:
            checkpoint()
            report('A identificar os dois cartões',0,'Acesso ao cartão de origem só para leitura.')
            with _lock_disk(ids[0]), _lock_disk(ids[2]):
                src, dst, root = clone_pair(*ids)
                require(src['disk'] == ids[0] and dst['disk'] == ids[2] and src['disk'] != dst['disk'],
                        'A origem coincide com o destino.')
                require(root.is_dir() and not root.is_symlink(), 'Origem inválida.')
                if prior:
                    require((src,dst,root)==prior[2], 'Os cartões mudaram. Volta a analisar.')
                def source_check():
                    clone_source_guard(src,root)
                def pair_check():
                    checkpoint()
                    require(clone_pair(*ids)==(src,dst,root),'Os cartões mudaram. Volta a analisar.')
                    source_check()
                # Durante passagens longas, parar se o leitor ou a montagem de origem mudar.
                last_check = time.monotonic()
                def watch():
                    nonlocal last_check
                    now = time.monotonic()
                    if now-last_check >= 10:
                        last_check = now
                        source_check()
                unit.watch_source = watch

                def meter(phase,fraction,detail):
                    checkpoint()
                    progress = .02 if phase=='A analisar a origem' else .04+.95*fraction
                    if prior:
                        # Reserva as restantes fases para formatação, arranque, cópia e releitura.
                        progress = .015+.084*progress
                        phase = 'A reconfirmar a MiSTer'
                    report(phase,progress,detail)

                marks = {}
                with anchor(root,source_check) as fd:
                    # A origem tem de ser a raiz da partição. Não é criada uma imagem no Mac.
                    tree,manifest,dirs,total,fingerprint = prepare_source(root,None,meter,marks)
                    require(root==tree,'Origem inválida.')
                    validate_space(dst['size'],root,manifest,dirs)
                    boot = next((r for r in manifest if r.casefold()=='linux/uboot.img'),None)
                    require(boot is not None,'Arranque inválido.')
                    with _file_at(fd,boot) as f:
                        image = f.read(515142)
                    require(len(image)==515141 and hashlib.sha256(image).hexdigest()==_ms_boot_sha,
                            'Arranque inválido.')
                    pair_check()
                    if prior:
                        require(fingerprint==prior[3],'O conteúdo da origem mudou. Volta a analisar.')
                    else:
                        checkpoint()
                        receipt = token([ids,fingerprint,secrets.token_hex(24)])
                        summary = number(len(manifest))+' ficheiros · '+csize(total)
                if not prior:
                    with self.lock:
                        checkpoint()
                        self.clone_ticket=(ids,receipt,(src,dst,root),fingerprint)
                        unit.send('verified',phase='Clonagem analisada',fraction=1,receipt=receipt,
                                  bytes=total,detail=summary)
                        self.finish(unit)
                    return
                pair_check()
                _streaming.ack = True
                def prompt_progress(phase,frac,detail):
                    checkpoint()
                    report(phase,.10,detail)
                with self.prompt, authorize_batch([(dst,unit.cid)],prompt_progress,unit.stop.is_set,options=unit.options) as sessions:
                    pair_check()
                    # Durante o diálogo podem ter sido adicionados, retirados ou alterados ficheiros.
                    current = {}
                    with anchor(root,source_check):
                        rescan,_,_ = _ms_scan(root,lambda *args:checkpoint(),current,volume=True)
                    require(rescan==root and current==marks,'O conteúdo da origem mudou. Volta a analisar.')
                    pair_check()
                    checkpoint()
                    uuid = install_boot(dst,unit.cid,image,sessions[unit.disk])
                source_check()
                checkpoint()
                install(dst,uuid,root,manifest,dirs,total)
        except Exception as exc:
            unit.fail(exc)
        finally:
            unit.watch_source = None
            self.finish(unit)
            _streaming.ack = False
            _streaming.job = None


    def start_format(self,p):
        require(set(p)-{'protectSource'}-_OPTION_KEYS=={'op','job','items','language','approved'} and p['op']=='fullFormat'
                and p['approved']=='APAGAR' and isinstance(p['job'],str)
                and re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',p['job'])
                and p['language'] in _LANGUAGES
                and isinstance(p['items'],list) and len(p['items'])==1,'A operação não foi confirmada.')
        row=p['items'][0]
        require(isinstance(row,dict) and set(row)=={'cid','disk'} and isinstance(row['disk'],str)
                and re.fullmatch(r'disk[1-9][0-9]*',row['disk']) and isinstance(row['cid'],str)
                and re.fullmatch('[0-9a-f]{64}',row['cid']),'Identificação inválida.')
        source=None
        if 'protectSource' in p:
            value=p['protectSource']
            require(isinstance(value,str) and '\x00' not in value and Path(value).is_absolute(),'Origem inválida.')
            source=Path(value)
        unit=Unit(p['job'],row,_write_options(p))
        with self.lock:
            require(not self.running,'Há cartões em preparação.')
            self.clone_ticket=None
            self.origin.clear()
            self.source=None
            self.variant='format'
            self.running[unit.disk]=unit
            self.pool.submit(self.full_format,unit,p['language'],source)

    def full_format(self,unit,language,source=None):
        _streaming.job=unit
        _streaming.language=language
        _streaming.ack=True
        try:
            with _lock_disk(unit.disk):
                checkpoint()
                card,_,volumes=select(unit.disk,unit.cid)
                _protect_format_source(source,volumes)
                checkpoint()
                with self.prompt, authorize_batch([(card,unit.cid)],report,unit.stop.is_set,purpose='format',options=unit.options) as sessions:
                    checkpoint()
                    current,_,volumes=select(unit.disk,unit.cid)
                    require(current==card,'O dispositivo mudou.')
                    _protect_format_source(source,volumes)
                    checkpoint()
                    _format_card(card,unit.cid,sessions[unit.disk])
        except Exception as exc:
            unit.fail(exc)
        finally:
            self.finish(unit)
            _streaming.ack=False
            _streaming.job=None

    def eject(self,p):
        require(set(p)=={'op','job','cid','disk','language'} and p['op']=='eject'
                and isinstance(p['job'],str)
                and re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',p['job'])
                and p['language'] in _LANGUAGES,'Pedido inválido.')
        key,cid,disk=p['job'],p['cid'],p['disk']
        require(isinstance(cid,str) and re.fullmatch('[0-9a-f]{64}',cid)
                and isinstance(disk,str) and re.fullmatch('disk[1-9][0-9]*',disk),'Identificação inválida.')
        # Serialize with scans and job admission. No helper, force option or raw access.
        with self.lock:
            require(not self.running and not self.scanning,'Há cartões em preparação.')
            try:
                _streaming.discovering=True
                with _lock_disk(disk):
                    card,_,volumes=select(disk,cid)
                    require(card['disk']==disk,'Identificação inválida.')
                    if self.source is not None and self.source.exists():
                        check_source_location(self.source,volumes)
                    same(card)
                    try:
                        launch(DU,'eject',disk)
                    except (OSError,ValueError) as exc:
                        raise ValueError('Ejeção não confirmada. Verifica o leitor no Finder. · '+_interrupt_text(exc)) from exc
            except Exception as exc:
                emit('ejected',job=key,cid=cid,state='error',detail=_interrupt_text(exc))
                return
            finally:
                _streaming.discovering=False
            self.clone_ticket=None
            emit('ejected',job=key,cid=cid,state='done',detail='Cartão ejetado.')

    def start_access(self,p):
        require(set(p)=={'op','job','items','language'} and p['op'] in ('testAccess','probeAccess')
                and isinstance(p['job'],str) and re.fullmatch(r'[A-Za-z0-9-]{1,64}',p['job'])
                and p['language'] in _LANGUAGES
                and isinstance(p['items'],list) and len(p['items'])==1,'Pedido inválido.')
        row=p['items'][0]
        require(isinstance(row,dict) and set(row)=={'cid','disk'} and isinstance(row['disk'],str)
                and re.fullmatch(r'disk[1-9][0-9]*',row['disk']) and isinstance(row['cid'],str)
                and re.fullmatch('[0-9a-f]{64}',row['cid']),'Identificação inválida.')
        unit=Unit(p['job'],row)
        with self.lock:
            require(not self.running,'Há cartões em preparação.')
            self.clone_ticket=None
            self.running[unit.disk]=unit
            previous=self.variant
            self.variant='access'
            self.pool.submit(self.test_access,unit,p['language'],previous,p['op']=='probeAccess')

    def test_access(self,unit,language,previous,automatic=False):
        _streaming.job=unit
        _streaming.language=language
        try:
            with _lock_disk(unit.disk):
                checkpoint()
                card=select(unit.disk,unit.cid)[0]
                if automatic:
                    # Ordinary user privileges only. Defer elevation to the confirmed operation.
                    try:
                        _probe_read_only(card)
                    except PermissionError as exc:
                        if exc.errno not in (errno.EACCES,errno.EPERM):
                            raise
                        checkpoint()
                        require(select(unit.disk,unit.cid)[0]==card,'O dispositivo mudou.')
                        unit.send('accessPending')
                        return
                    checkpoint()
                    require(select(unit.disk,unit.cid)[0]==card,'O dispositivo mudou.')
                    unit.send('verified',phase='Leitura autorizada',fraction=1,
                              detail='Primeiro setor lido. Nenhum dado foi gravado.')
                    return
                with self.prompt, authorize_batch([(card,unit.cid)],report,unit.stop.is_set,purpose='access') as sessions:
                    checkpoint()
                    require(select(unit.disk,unit.cid)[0]==card,'O dispositivo mudou.')
                    peer,stream=sessions[unit.disk]
                    _send(peer,task='access')
                    require(_receive(stream)=={'ok':'access'},'Não foi possível confirmar o acesso ao cartão.')
                    checkpoint()
                    require(select(unit.disk,unit.cid)[0]==card,'O dispositivo mudou.')
                checkpoint()
                unit.send('verified',phase='Leitura autorizada',fraction=1,
                          detail='Primeiro setor lido. Nenhum dado foi gravado.')
        except Exception as exc:
            unit.fail(exc)
        finally:
            with self.lock:
                self.variant=previous
                self.finish(unit)
            _streaming.job=None

    def start_backup(self,p):
        # Este pedido nunca passa pela preparação, mesmo se receber campos de uma instalação.
        require(set(p)=={'op','job','items','target','language'} and isinstance(p['job'],str)
                and re.fullmatch(r'[A-Za-z0-9-]{1,64}',p['job']) and p['language'] in _LANGUAGES
                and isinstance(p['items'],list) and len(p['items'])==1 and isinstance(p['target'],str)
                and '\x00' not in p['target'] and Path(p['target']).is_absolute(),'Pedido inválido.')
        row=p['items'][0]
        require(isinstance(row,dict) and set(row)=={'cid','disk'} and isinstance(row['disk'],str)
                and re.fullmatch(r'disk[1-9][0-9]*',row['disk']) and isinstance(row['cid'],str)
                and re.fullmatch('[0-9a-f]{64}',row['cid']),'Identificação inválida.')
        unit=Unit(p['job'],row)
        with self.lock:
            require(not self.running,'Há cartões em preparação.')
            self.origin.clear()
            self.source=None
            self.clone_ticket=None
            self.variant='backup'
            self.running[unit.disk]=unit
            self.pool.submit(self.backup,unit,Path(p['target']),p['language'])

    def backup(self,unit,target,language):
        _streaming.job=unit
        _streaming.language=language
        try:
            with _lock_disk(unit.disk):
                checkpoint()
                report('A confirmar o cartão de origem',0,'A identificar o leitor e o cartão.')
                card,_,volumes=select_backup(unit.disk,unit.cid)
                ticket=backup_preflight(target,card,volumes)
                checkpoint()
                ejected=False
                def copy(output):
                    nonlocal ejected
                    with self.prompt, authorize_batch([(card,unit.cid)],report,unit.stop.is_set,purpose='backup') as sessions:
                        checkpoint()
                        current,_,mounted=select_backup(unit.disk,unit.cid)
                        require(current==card,'O dispositivo mudou.')
                        require(backup_preflight(target,card,mounted)==ticket,'A pasta de destino do backup mudou.')
                        checkpoint()
                        report('A desmontar o cartão',.02,'Acesso ao cartão só para leitura.')
                        launch(DU,'unmountDisk',unit.disk)
                        try:
                            _backup_guard(card)
                            digest=backup_receive(*sessions[unit.disk],card,output)
                        finally:
                            # Não voltar a montar em modo de escrita, mesmo após cancelamento.
                            with contextlib.suppress(Exception):
                                _backup_guard(card)
                                launch(DU,'eject',unit.disk)
                                ejected=True
                        return digest
                digest=save_backup(target,card,volumes,copy,ticket)
                note='Cartão ejetado.' if ejected else 'Ejeção não confirmada. Verifica o leitor no Finder.'
                unit.send('done',phase='Backup verificado',detail=note+' · SHA-256 '+digest,
                          bytes=card['size'],fraction=1,receipt=digest)
        except Exception as exc:
            unit.fail(exc)
        finally:
            self.finish(unit)
            _streaming.job=None

    def set_readback(self,p):
        # Never reject or finish an entire batch over a stale single-card action.
        if (set(p)!={'op','job','cid','enabled'} or type(p['enabled']) is not bool
                or not isinstance(p['job'],str) or not isinstance(p['cid'],str)):
            return
        with self.lock:
            for unit in self.running.values():
                if unit.key==p['job'] and unit.cid==p['cid']:
                    unit.change_readback(p['enabled'])
                    return

    def cancel(self,key,cid):
        with self.lock:
            for j in self.running.values():
                if j.key==key and j.cid==cid: j.stop.set()

    def batch(self,src,units,write,raw=False,kind='mister',language='pt'):
        _streaming.language=language
        def active(): return [j for j in units if not j.finished and not j.stop.is_set()]
        def notify(phase,frac,detail):
            if not active(): raise Cancelled()
            for j in active():
                j.send('progress',phase=phase,fraction=frac,detail=detail)
        def meter(phase,frac,detail):
            base,span={'A validar o arquivo':(0,.15),'A extrair a cópia':(.15,.35),
                       'A analisar a origem':(.50,0),'A verificar os ficheiros':(.50,.49),
                       'Origem verificada':(.99,0),'Origem em memória':(.99,0)}.get(phase,(0,.99))
            if raw or src.is_dir(): base,span=(0,.99)
            f=base+span*frac
            notify(phase,.01+.09*f if write else f,detail)
        try:
            notify('A confirmar os destinos',-1,'A verificar a identidade dos cartões.')
            for j in units:
                try:
                    j.card,j.row,volumes=select(j.disk,j.cid)
                    check_source_location(src,volumes)
                except Exception as e:
                    j.fail(e)
                    self.finish(j)
            if not active(): raise Cancelled()
            eligible=active()
            for j in units:
                if j not in eligible and not j.finished:
                    j.fail(Cancelled())
                    self.finish(j)
            with contextlib.ExitStack() as helpers:
                sessions={}
                if write:
                    # Só os pedidos de autorização são serializados. Passagens e cópias são independentes.
                    with self.prompt:
                        mode={'purpose':'image'} if raw else {}
                        mode['options']=units[0].options
                        sessions=helpers.enter_context(authorize_batch(
                            [(j.card,j.cid) for j in eligible], notify, lambda:not active(),**mode))
                if raw:
                    if kind=='fusion':
                        notify('A conferir o Mr. Fusion',.012,'A validar a versão 2.10 do instalador.')
                        check_fusion_archive(src)
                    root,total,fp=self.origin.disk_image(src,meter)
                    if kind=='fusion': check_fusion_image(root,total,fp)
                    meter('Imagem verificada',1,csize(total)+' · SHA-256 '+fp)
                else:
                    root,manifest,dirs,total,fp=self.origin.get(src,meter)
                if write and not raw:
                    with _ms_open(root/'linux/uboot.img') as f: image=f.read(515142)
                    require(len(image)==515141 and hashlib.sha256(image).hexdigest()==_ms_boot_sha,'Arranque inválido.')
                else: image=None
                def worker(j):
                    _streaming.job=j
                    peer=None
                    try:
                        if write: peer=sessions[j.disk][0]
                        checkpoint()
                        with _lock_disk(j.disk):
                            proof=token([j.cid,str(src),fp,kind])
                            require(not j.proof or proof==j.proof,'A origem ou o cartão mudou. Volta a verificar.')
                            if raw:
                                if kind=='fusion':
                                    require(j.card['size']>=2000000000,'O Mr. Fusion requer um cartão de pelo menos 2 GB.')
                                _flash_limits(j.card,total,fp)
                                require(self.origin.marks==_statmark(root),'O ficheiro de imagem mudou.')
                            else:
                                validate_space(j.card['size'],root,manifest,dirs)
                            now,_,volumes=select(j.disk,j.cid)
                            require(now==j.card,'O dispositivo mudou.')
                            check_source_location(src,volumes)
                            check_source_location(root,volumes)
                            checkpoint()
                            if not write:
                                summary=('SHA-256 '+fp if raw else number(len(manifest))+' ficheiros')
                                emit('verified',phase='Imagem verificada' if raw else 'Origem verificada',
                                     detail=summary+' · '+csize(total)+' · cartão intacto.',receipt=proof,fraction=1)
                                return
                            _streaming.ack=True
                            if raw:
                                install_boot(j.card,j.cid,None,sessions[j.disk],raw=(root,total,fp))
                                return
                            uuid=install_boot(j.card,j.cid,image,sessions[j.disk])
                            with contextlib.suppress(OSError): peer.shutdown(socket.SHUT_RDWR)
                            peer=None
                            checkpoint()
                            install(j.card,uuid,root,manifest,dirs,total)
                    except Exception as e:
                        j.fail(e)
                    finally:
                        if peer is not None:
                            with contextlib.suppress(OSError): peer.shutdown(socket.SHUT_RDWR)
                        self.finish(j)
                        _streaming.job=None
                        _streaming.ack=False
                with ThreadPoolExecutor(max_workers=len(eligible)) as lanes:
                    waiting=[lanes.submit(worker,j) for j in eligible]
                    for f in waiting: f.result()
        except Exception as e:
            for j in units:
                if not j.finished:
                    j.fail(e)
                    self.finish(j)
        finally:
            for j in units:
                if not j.finished:
                    j.fail(Cancelled())
                    self.finish(j)

    def handle(self,p):
        op=p.get('op')
        if op=='cancelSource':
            require(set(p)=={'op','job'},'Pedido inválido.')
            with self.lock:
                if self.source_job and self.source_job[0]==p['job']: self.source_job[1].set()
            return
        with self.lock:
            require(self.source_job is None,'A origem está a ser verificada.')
        if op=='validateSource': return self.start_source(p)
        if op=='setReadback': return self.set_readback(p)
        require(op in ('write','clone','fullFormat') or not _OPTION_KEYS.intersection(p),'Opções de gravação inválidas.')
        if op=='list': self.scan()
        elif op=='listBackup': self.scan(backup=True)
        elif op=='listClone': self.scan(clone=True)
        elif op in ('analyseClone','clone'): self.start_clone(p)
        elif op=='eject': self.eject(p)
        elif op=='fullFormat': self.start_format(p)
        elif op in ('testAccess','probeAccess'): self.start_access(p)
        elif op=='backup': self.start_backup(p)
        elif op in ('validate','write'): self.start(p)
        elif op=='cancel': self.cancel(p['job'],p['cid'])
        elif op=='release':
            with self.lock:
                require(not self.running,'Há cartões em preparação.')
                self.origin.clear()
                self.source=None
                self.clone_ticket=None
                emit('released')
        else: raise ValueError('Pedido desconhecido.')

    def close(self):
        with self.lock:
            if self.source_job: self.source_job[1].set()
            for u in self.running.values(): u.stop.set()
        self.pool.shutdown(wait=True)
        self.origin.clear()

# V3 staging extension. Keep the V2 authorization/physical job handlers intact.
# The displayed identities must match the role-specific V2 selection guards.
def preview_card_rows(exclude=(),*,reading=False):
    rows=plistlib.loads(launch(DU,'list','-plist','physical'))['AllDisksAndPartitions']
    result=[]
    for record in rows:
        disk=record.get('DeviceIdentifier','')
        if disk in exclude:
            continue
        try:
            card,row,volumes=snapshot(disk,reading=reading)
        except (OSError,ValueError,KeyError):
            continue
        row=dict(row,previewInstallation='unknown')
        try:
            # The prepared-installation probe is read-only. Never substitute
            # its role-specific ID for the preparation/formatting target ID.
            if reading:
                source,source_row,source_volumes=card,row,volumes
            else:
                source,source_row,source_volumes=snapshot(disk,reading=True)
                require(dict(source,readOnly=False)==dict(card,readOnly=False),
                        'O cartão ou o leitor mudou.')
            checked,root=_clone_mount(source,source_row,source_volumes)
            clone_source_guard(checked,root)
            row['previewInstallation']='prepared'
        except FileNotFoundError:
            row['previewInstallation']='notPrepared'
        except (OSError,ValueError,KeyError):
            pass
        try:
            fresh,live,_=snapshot(disk,reading=reading)
            if fresh!=card or live['id']!=row['id']: continue
        except (OSError,ValueError,KeyError):
            continue
        result.append(row)
    return result

class LegacyCompatibleStudio(Studio):
    def start(self,p):
        items=p.get("items")
        if isinstance(items,list) and any(isinstance(i,dict) and "holdForUpdate" in i for i in items):
            require(p.get("op")=="write" and p.get("format")=="mister" and len(items)==1 and
                    items[0].get("holdForUpdate") is True,"Pedido de atualização pós-preparação inválido.")
        return super().start(p)

    def scan(self,backup=False,clone=False):
        if clone:
            return super().scan(clone=True)
        with self.lock:
            if self.scanning: return
            self.scanning=True
            exclude=list(self.running)
        def work():
            _streaming.discovering=True
            kind='backupCards' if backup else 'cards'
            try:
                cards=preview_card_rows(exclude,reading=backup)
                with self.lock:
                    self.scanning=False
                    emit(kind,cards=[c for c in cards if c['disk'] not in self.running])
            except Exception as exc:
                with self.lock:
                    self.scanning=False
                    emit('backupScanError' if backup else 'scanError',
                         detail=_interrupt_text(exc))
            finally:
                _streaming.discovering=False
        self.pool.submit(work)

    # Inherit Studio.handle, including original confirmation packets, source
    # validation, writable/readonly roles, locks and the privileged helper.
    # Update All never enters this service's physical preparation handlers.


"""Bounded recovery only while the original partition layout is intact.

Inserted into the V3 staged engine. Never relax the raw-device guard,
force-unmount, terminate a system process, or retry a destructive command.
"""
_V3_MOUNTED_MESSAGE='O volume continua em uso. Fecha as janelas que estiverem a usá-lo.'

def _v3_unmount_busy(exc):
    text=str(exc).casefold()
    return (text.startswith('diskutil unmountdisk (') and
            any(fragment in text for fragment in ('could not be unmounted',
                'failed to unmount','resource busy','was dissented','dissenter')))

def _v3_unmount_original(card,cid,*,initial=False):
    disk=card['disk']
    for attempt in range(3):
        checkpoint()
        same(card)
        # Only reselect the original layout while a volume is mounted:
        # diskutil may omit its labels/UUID after a successful unmount.
        # The first preflight already validated select(disk,cid).
        initial_call=initial and attempt==0
        mounted=initial_call or _mounted(disk)
        if mounted and not initial_call:
            require(select(disk,cid)[0]==card,'O dispositivo mudou.')
        try:
            if mounted:
                launch(DU,'unmountDisk',disk)
        except ValueError as exc:
            if not _v3_unmount_busy(exc) or attempt==2:
                raise
        else:
            try:
                _ensure_dismounted(card)
                checkpoint()
                return
            except ValueError as exc:
                # A reinserted/replaced card or any other error is terminal.
                if str(exc)!=_V3_MOUNTED_MESSAGE or attempt==2:
                    raise
        checkpoint()
        time.sleep((0.35,0.8)[attempt])
    raise ValueError(_V3_MOUNTED_MESSAGE)


"""V3-only optional post-preparation handoff.

The old destination ID is invalid after partition creation. Emit the new
identity only after the prepared mount and same reader have been checked.
The UI must rediscover that exact ID before presenting the choice.
"""
def v3_hold_prepared(card,uuid,unit,verify,total,file_count,removed,guard):
    if not getattr(unit,"hold_for_update",False):
        return False
    checkpoint()
    guard()
    current,row,volumes=snapshot(card["disk"])
    require(current==card,"O cartão ou o leitor mudou.")
    require(any(v.get("DeviceIdentifier")==card["disk"]+"s1" and v.get("VolumeUUID")==uuid
                for v in volumes),"A nova partição mudou.")
    path=mount_data(card,uuid)
    guard()
    checkpoint()
    require(row.get("id"),"Não foi possível confirmar o cartão preparado.")
    summary=" ficheiros verificados · " if verify else " ficheiros copiados · Sem verificação do destino. · "
    emit("done",phase="Cartão preparado e montado",fraction=1,bytes=total,readback=verify,
         mountedID=row["id"],detail=number(file_count)+summary+csize(total)+
         " · "+number(removed)+" metadados removidos. Mantém o cartão ligado para Update All ou Ejetar.")
    return True


def studio_session():
    service=LegacyCompatibleStudio()
    try:
        for line in sys.stdin:
            p={}
            try:
                require(len(line)<65536,'Pedido demasiado grande.')
                p=json.loads(line)
                require(isinstance(p,dict),'Pedido incorreto.')
                service.handle(p)
            except Exception as exc:
                emit('rejected',job=p.get('job','') if isinstance(p,dict) else '',detail=_interrupt_text(exc))
    finally:
        service.close()


# Imagens de disco. A seleção explícita deste modo é feita na interface.
# Para fontes comprimidas a cópia privada é partilhada pelas vias da sessão.
_IMAGE_MAX_SIZE = 2**41
_IMAGE_RESERVE = 1024**3
_IMAGE_EXT = ('.img', '.raw', '.iso')
_PACKED_EXT = tuple(ext+suffix for ext in _IMAGE_EXT for suffix in ('.gz','.xz'))


def image_checksum_paths(source):
    source = Path(source)
    return (source.with_name(source.name + '.sha256'), source.with_name(source.stem + '.sha256'))


def _image_size(n):
    require(0 < n <= _IMAGE_MAX_SIZE and n % 512 == 0,
            'O tamanho da imagem tem de ser um múltiplo positivo de 512 bytes, até 2 TiB.')


def _image_sidecars(source, stream, meter):
    exact, short = image_checksum_paths(source)
    files = [exact.name]
    expanded = None
    if source.name.lower().endswith(_PACKED_EXT) and os.path.lexists(short):
        # foo.img.sha256 normalmente refere-se à imagem já descomprimida.
        # Se o próprio ficheiro nomear foo.img.gz, valida-se antes a origem comprimida.
        with _ms_open(short) as f:
            raw = f.read(4097)
        line = raw.decode('utf-8-sig').strip()
        match = re.fullmatch(r'([0-9a-fA-F]{64})(?:[ \t]+\*?(.+))?', line)
        require(len(raw) <= 4096 and match, 'Soma SHA-256 inválida em ' + short.name)
        name = Path(match[2]).name if match[2] else source.stem
        require(name in (source.name, source.stem), 'Soma SHA-256 de outro ficheiro em ' + short.name)
        if name == source.stem:
            expanded = match[1].lower()
        else:
            files.append(short.name)
    else:
        files.append(short.name)
    _ms_checksum(source, stream, meter, filenames=files)
    return expanded


def _image_input(stream, length):
    while length:
        block = stream.read(min(length, _ms_chunk))
        require(block, 'A imagem está truncada.')
        length -= len(block)
        yield block


def _image_inflate(stream, length, fmt):
    # Limites explícitos de memória, inclusive quando o cabeçalho XZ pede um dicionário enorme.
    import zlib
    if fmt == 'xz':
        import lzma
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=256 * 1024**2)
        errors = (lzma.LZMAError,)
    else:
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS if fmt == 'gz' else -zlib.MAX_WBITS)
        errors = (zlib.error,)
    try:
        for data in _image_input(stream, length):
            require(not decoder.eof, 'Dados inesperados após a imagem comprimida.')
            while True:
                chunk = decoder.decompress(data, _ms_chunk)
                if chunk:
                    yield chunk
                if decoder.eof:
                    require(not decoder.unused_data, 'Dados inesperados após a imagem comprimida.')
                    break
                if fmt == 'xz':
                    if decoder.needs_input:
                        break
                    data = b''
                else:
                    data = decoder.unconsumed_tail
                    if not data:
                        break
    except errors as exc:
        raise ValueError('A imagem comprimida está danificada ou exige demasiada memória.') from exc
    require(decoder.eof, 'A imagem comprimida está incompleta.')


def _image_zip(stream):
    # Verificar o tamanho do diretório antes de o ZipFile carregar em memória, incluindo ZIP64.
    end = zipfile._EndRecData(stream)
    require(end and end[zipfile._ECD_SIZE] <= 1024**2 and 1 <= end[zipfile._ECD_ENTRIES_TOTAL] <= 129,
            'ZIP inválido ou com entradas em excesso.')
    stream.seek(0)
    image, directories, seen = None, [], {}
    with zipfile.ZipFile(stream) as archive:
        require(len(archive.infolist()) <= 129, 'Demasiadas entradas no ZIP.')
        for entry in archive.infolist():
            directory = entry.is_dir()
            name = _ms_entry(entry.orig_filename, directory, seen)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            require(name and not (entry.flag_bits & 1) and kind in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                    and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    'Entrada ZIP especial, encriptada ou não suportada.')
            if directory:
                require(entry.file_size == 0, 'Pasta ZIP com dados inesperados.')
                directories.append(name)
            else:
                require(image is None and name.lower().endswith(_IMAGE_EXT),
                        'O ZIP deve conter uma única imagem IMG, RAW ou ISO e nenhum outro ficheiro.')
                image = entry
                leaf = name
        require(image and all(leaf.startswith(p + '/') for p in directories),
                'O ZIP deve conter uma única imagem de disco.')
        _image_size(image.file_size)
        # Valida também o cabeçalho local e o nome. A posição seguinte inicia os dados.
        with archive.open(image, 'r'):
            offset = stream.tell()
        require(image.compress_size > 0 and offset + image.compress_size <= archive.start_dir,
                'Dados da imagem fora dos limites do ZIP.')
        stream.seek(offset)
        return image


def prepare_image(source: Path, workspace: Path, report, *, stream_gzip=False):
    """Devolve caminho, número exato de bytes e SHA-256 sobre a imagem a gravar."""
    import zlib
    source = Path(source)
    name = source.name.lower()
    raw = name.endswith(_IMAGE_EXT)
    direct = stream_gzip and name.endswith(".img.gz")
    require(raw or name.endswith(_PACKED_EXT+('.zip',)),
            'Escolhe uma imagem IMG, RAW, ISO, IMG.XZ, IMG.GZ ou um ZIP com uma única imagem.')
    require(not source.is_symlink(), 'Escolhe o ficheiro original da imagem.')
    current, last, start = '', 0.0, 0.0
    def tick(phase, fraction, detail):
        nonlocal current, last
        now = time.monotonic()
        if phase != current or now - last >= 1:
            report(phase, max(0.0, min(1.0, fraction)), detail)
            current, last = phase, now
    def check_meter(phase, fraction, detail):
        nonlocal start
        start = .24
        tick(phase, start * fraction, detail)

    private = None
    try:
        with _ms_open(source) as stream:
            length = os.fstat(stream.fileno()).st_size
            require(length > 0, 'O ficheiro da imagem está vazio.')
            if raw:
                _image_size(length)
            expected_sha = _image_sidecars(source, stream, check_meter)
            path = source
            original = length if raw else 0
            entry = None
            if raw:
                chunks = _image_input(stream, length)
            elif name.endswith('.zip'):
                entry = _image_zip(stream)
                original = entry.file_size
                if entry.compress_type == zipfile.ZIP_STORED:
                    require(entry.compress_size == original, 'Tamanho da imagem ZIP incorreto.')
                    chunks = _image_input(stream, original)
                else:
                    chunks = _image_inflate(stream, entry.compress_size, 'deflate')
            else:
                chunks = _image_inflate(stream, length, source.suffix.lower()[1:])

            if not raw and not direct:
                workspace = Path(workspace)
                workspace.mkdir(parents=True, exist_ok=True)
                private = Path(tempfile.mkdtemp(prefix='sd-image-', dir=workspace))
                path = private / 'disk.img'
                budget = shutil.disk_usage(private).free - _IMAGE_RESERVE
                require(budget >= max(512, original), 'Espaço insuficiente no Mac para extrair a imagem.')
            h, total, crc = hashlib.sha256(), 0, 0
            stage = 'A verificar a imagem' if raw else 'A descomprimir a imagem'
            tick(stage, start, source.name)
            with (contextlib.nullcontext() if (raw or direct) else path.open('xb')) as out:
                for block in chunks:
                    total += len(block)
                    require(total <= _IMAGE_MAX_SIZE and (not original or total <= original),
                            'Imagem maior do que o tamanho permitido ou declarado.')
                    if out is not None:
                        require(total <= budget and shutil.disk_usage(private).free >= _IMAGE_RESERVE + len(block),
                                'Espaço insuficiente no Mac para extrair a imagem.')
                        require(out.write(block) == len(block), 'Escrita incompleta da imagem temporária.')
                    if entry:
                        crc = zlib.crc32(block, crc)
                    h.update(block)
                    progress = total / original if original else stream.tell() / length
                    tick(stage, start + (.99 - start) * progress, csize(total))
            _image_size(total)
            require(not original or total == original, 'A imagem está truncada.')
            require(not entry or crc == entry.CRC, 'A imagem não passou na verificação CRC do ZIP.')
            digest = h.hexdigest()
            require(expected_sha is None or digest == expected_sha,
                    'O SHA-256 da imagem descomprimida difere do valor de referência.')
            require(path.stat().st_size == (length if direct else total), 'O tamanho da imagem mudou durante a preparação.')
            tick('Imagem verificada', 1.0, csize(total) + ' · SHA-256 ' + digest)
            return path, total, digest
    except BaseException:
        if private is not None:
            shutil.rmtree(private, ignore_errors=True)
        raise




# Gravação em bruto. O processo privilegiado nunca recebe o caminho da imagem.
# Cada pedido confirma a posição anterior e autoriza um único bloco sequencial.
def _flash_bounds(length, digest, capacity):
    require(type(length) is int and 0 < length <= capacity and length % 512 == 0,
            'A imagem tem de caber no cartão e ocupar setores completos de 512 bytes.')
    require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest),
            'O SHA-256 da imagem é inválido.')


def _flash_meter(length, reading):
    start = last = time.monotonic()
    phase = 'A verificar a imagem' if reading else 'A gravar a imagem'
    # Reserve room for a last-minute opt-in so progress never moves backwards.
    reserve = isinstance(getattr(_streaming, 'job', None), Unit) or _current_options()[1] != 'off'
    low, span = (.79, .185) if reading else (.51, .27 if reserve else .465)

    def update(done):
        nonlocal last
        now = time.monotonic()
        if 0 < done < length and now - last < .5:
            return
        last = now
        elapsed = max(.001, now - start)
        speed = done / elapsed
        emit('progress', phase=phase, fraction=low + span * (done / length),
             detail=_throughput(done, length, elapsed), speed=speed,
             eta=(length - done) / speed if speed else None)
    return update


def _aligned_gzip(stream, compressed_size, length):
    # Reúne no máximo dois blocos. Só entrega o último depois de confirmar o fim e o CRC.
    pending = bytearray()
    total = 0
    for data in _image_inflate(stream, compressed_size, 'gz'):
        checkpoint()
        total += len(data)
        require(total <= length, 'O tamanho da imagem mudou.')
        pending.extend(data)
        while len(pending) > MIB or (len(pending) == MIB and total < length):
            yield bytes(pending[:MIB])
            del pending[:MIB]
    require(total == length and not stream.read(1), 'O tamanho da imagem mudou.')
    if pending:
        yield bytes(pending)


def _flash_at(packet, field, offset):
    # JSON booleans and floats must not compare equal to integer offsets.
    return (isinstance(packet, dict) and len(packet) == 1 and
            type(packet.get(field)) is int and packet[field] == offset)


def _flash_receipt(stream, expected, length, digest):
    message = _receive(stream)
    require(message == {'ok': expected, 'length': length, 'sha256': digest}
            and type(message['length']) is int,
            'A releitura da imagem não foi confirmada.' if expected == 'flash' else 'Sincronização interrompida.')


def flash_sender(peer, stream, path, length, digest):
    """Envia apenas a imagem selecionada. Uma falha fecha este canal, nunca o lote."""
    try:
        _flash_bounds(length, digest, 2**41)
        checkpoint()
        path = Path(path)
        with _ms_open(path) as source:
            before = _mark_tuple(os.fstat(source.fileno()))
            compressed = path.name.lower().endswith('.img.gz')
            require(compressed or before[3] == length, 'O tamanho da imagem mudou.')
            chunks = _aligned_gzip(source, before[3], length) if compressed else _image_input(source, length)
            checksum = hashlib.sha256()
            live = isinstance(getattr(_streaming, 'job', None), Unit)
            if live:
                _readback_begin()
            meter = _flash_meter(length, False)
            offset = 0
            while True:
                require(_flash_at(_receive(stream), 'write', offset), 'Posição de gravação inesperada.')
                checkpoint()
                meter(offset)
                if offset == length:
                    break
                count = min(MIB, length - offset)
                block = next(chunks, b'')
                require(len(block) == count, 'Leitura incompleta da imagem de origem.')
                checksum.update(block)
                if offset + count == length:
                    require(checksum.hexdigest() == digest, 'O SHA-256 da imagem de origem mudou.')
                    require(next(chunks, None) is None and not source.read(1) and _mark_tuple(os.fstat(source.fileno())) == before
                            and _statmark(path) == before, 'A imagem mudou durante a gravação.')
                checkpoint()
                peer.sendall(block)
                offset += count
        checkpoint()
        if live:
            # The helper has verified every transmitted byte before accepting sync.
            # Only decide whether to read back after the flush has succeeded.
            _send(peer, task='sync', readback='pending')
            _flash_receipt(stream, 'synced', length, digest)
            checkpoint()
            verify = _readback_enter()
            _send(peer, readback=verify)
        else:
            _send(peer, task='sync')
            verify = _current_options()[1] != 'off'
        offset = 0
        while verify and offset < length:
            require(_flash_at(_receive(stream), 'read', offset), 'Posição de verificação inesperada.')
            checkpoint()
            if offset == 0:
                meter = _flash_meter(length, True)
            meter(offset)
            checkpoint()
            if live and _readback_stopped():
                _send(peer, stopReadback=offset)
                verify = False
                break
            _send(peer, ack=offset)
            offset += min(MIB, length - offset)
        _flash_receipt(stream, 'flash' if verify else 'written', length, digest)
        checkpoint()
        if live:
            verify = _readback_close(verify)
        if verify:
            meter(length)
        return verify
    except BaseException:
        with contextlib.suppress(OSError):
            peer.shutdown(socket.SHUT_RDWR)
        raise


def flash_receiver(sock, stream, card, length, digest, *, opened=None):
    """O SHA-256 dos dados recebidos é obrigatório, mesmo sem releitura do destino."""
    _flash_bounds(length, digest, card['size'])
    _ensure_dismounted(card)
    erase,verification=_current_options()
    verify=verification!='off'
    live = False
    with (contextlib.nullcontext(opened) if opened is not None else _raw_device(card,'r+b')) as device:
        for reading in (False, True):
            if reading and not verify:
                break
            offset = 0
            checksum = hashlib.sha256()
            device.seek(0)
            _ensure_dismounted(card)
            last_check = time.monotonic()
            while offset < length:
                count = min(MIB, length - offset)
                if reading:
                    _send(sock, read=offset)
                    reply = _receive(stream)
                    if live and _flash_at(reply, 'stopReadback', offset):
                        verify = False
                        break
                    require(_flash_at(reply, 'ack', offset), 'Verificação interrompida.')
                else:
                    _send(sock, write=offset)
                    block = stream.read(count)
                    require(len(block) == count, 'A transmissão da imagem foi interrompida.')
                if time.monotonic() - last_check >= 10:
                    _ensure_dismounted(card)
                    last_check = time.monotonic()
                if reading:
                    block = device.read(count)
                    require(len(block) == count, 'Leitura incompleta no setor ' + str(offset // 512) + '.')
                checksum.update(block)
                if offset + count == length:
                    require(checksum.hexdigest() == digest,
                            'O SHA-256 do cartão difere da imagem.' if reading else 'O SHA-256 da transmissão diverge.')
                if not reading:
                    if offset==0 and erase=='quick':
                        _clear_old_gpt(device,card['size'],length,lambda:_ensure_dismounted(card))
                        device.seek(0)
                        _ensure_dismounted(card)
                    require(device.write(block) == count, 'Escrita incompleta no setor ' + str(offset // 512) + '.')
                offset += count
            _ensure_dismounted(card)
            if not reading:
                _send(sock, write=length)
                request = _receive(stream)
                live = request == {'task': 'sync', 'readback': 'pending'}
                require(live or request == {'task': 'sync'}, 'Sincronização interrompida.')
                launch('/bin/sync')
                if live:
                    _ensure_dismounted(card)
                    _send(sock, ok='synced', length=length, sha256=digest)
                    choice = _receive(stream)
                    require(isinstance(choice, dict) and set(choice) == {'readback'}
                            and type(choice['readback']) is bool, 'Verificação interrompida.')
                    verify = choice['readback']
            _ensure_dismounted(card)
    receipt=dict(ok='flash' if verify else 'written', length=length, sha256=digest)
    if opened is not None: return receipt
    _send(sock,**receipt)



# O acesso ao cartão de origem é independente dos pedidos de instalação.
# Mesmo que o canal receba um pedido de gravação, este auxiliar só pode ler.
def list_backups(exclude=()):
    return list_cards(exclude, reading=True)


def select_backup(disk, cid):
    card, row, volumes = snapshot(disk, reading=True)
    require(row['id'] == cid, 'O cartão foi trocado ou o conteúdo do volume mudou. Atualiza e volta a verificar.')
    return card, row, volumes


def backup_same(card):
    # As etiquetas podem desaparecer depois de desmontar a partição.
    require(physical(card['disk'], reading=True)[0] == card, 'O cartão ou o leitor mudou. Operação interrompida.')


def _backup_size(card):
    length = card['size']
    require(type(length) is int and 0 < length < 2**41 and length % 512 == 0, 'Tamanho de cartão inválido.')
    return length


def _backup_guard(card):
    backup_same(card)
    require(not _mounted(card['disk']), 'O volume continua em uso. Fecha as janelas que estiverem a usá-lo.')


@contextlib.contextmanager
def _backup_device(card):
    _backup_guard(card)
    fd = _open_card_fd(card,False)
    try:
        require(stat.S_ISCHR(os.fstat(fd).st_mode), 'Esperava o dispositivo físico do cartão.')
        _backup_guard(card)
        with os.fdopen(fd, 'rb', buffering=0, closefd=False) as device:
            yield device
    finally:
        os.close(fd)


def backup_helper(sock, stream, identity, disk):
    """Lê o cartão de ponta a ponta. Nunca recebe um caminho de ficheiro."""
    require(_receive(stream) == {'task': 'backup'}, 'Operação inicial inválida.')
    card = physical(disk, reading=True)[0]
    require(token(card) == identity, 'O leitor ou o cartão mudou.')
    length = _backup_size(card)
    checksum = hashlib.sha256()
    with _backup_device(card) as device:
        last = time.monotonic()
        offset = 0
        while offset < length:
            require(_receive(stream) == {'read': offset}, 'Posição de leitura inesperada.')
            if time.monotonic() - last >= 10:
                _backup_guard(card)
                last = time.monotonic()
            count = min(MIB, length - offset)
            block = device.read(count)
            require(len(block) == count, 'Leitura incompleta no setor ' + str(offset // 512) + '.')
            checksum.update(block)
            _send(sock, read=offset)
            sock.sendall(block)
            offset += count
    _backup_guard(card)
    _send(sock, ok='backup', length=length, sha256=checksum.hexdigest())


def backup_receive(peer, stream, card, output):
    """Recebe blocos na conta do utilizador. O processo autorizado não abre o destino."""
    try:
        length = _backup_size(card)
        checksum = hashlib.sha256()
        checkpoint()
        report('A ler o cartão', .03, csize(length))
        _send(peer, task='backup')
        start = last = time.monotonic()
        offset = 0
        while offset < length:
            checkpoint()
            _send(peer, read=offset)
            require(_receive(stream) == {'read': offset}, 'Posição de leitura inesperada.')
            count = min(MIB, length - offset)
            block = stream.read(count)
            require(len(block) == count, 'A transmissão da imagem foi interrompida.')
            checkpoint()
            require(output.write(block) == count, 'Escrita incompleta da imagem temporária.')
            checksum.update(block)
            offset += count
            now = time.monotonic()
            if now - last >= .5 or offset == length:
                report('A ler o cartão', .03 + .66 * (offset / length), _throughput(offset, length, now - start))
                last = now
        digest = checksum.hexdigest()
        require(_receive(stream) == {'ok': 'backup', 'length': length, 'sha256': digest},
                'O SHA-256 da transmissão diverge.')
        checkpoint()
        return digest
    except BaseException:
        with contextlib.suppress(OSError):
            peer.shutdown(socket.SHUT_RDWR)
        raise



# Criação de imagens. Só o processo do utilizador conhece os nomes no Mac.
_BACKUP_EXISTS = 'O backup ou um ficheiro SHA-256 já existe. Escolhe outro nome.'
_BACKUP_DIR = 'A pasta de destino do backup mudou.'
_BACKUP_CHANGED = 'O backup mudou durante a verificação.'
_BACKUP_SIZE = 'O tamanho do backup não corresponde ao cartão.'
_BACKUP_FAT = 'O formato FAT32 não suporta imagens de 4 GiB ou mais.'
_BACKUP_SPACE = 'Espaço insuficiente para continuar o backup com 1 GiB livre.'


def _backup_ticket(path, card, volumes):
    folder = path.parent.resolve(strict=True)
    meta = folder.stat()
    mounts = tuple(v.get('MountPoint') for v in volumes)
    return (path, token(card), mounts, folder, meta.st_dev, meta.st_ino)


def _backup_fat(folder):
    if sys.platform != 'darwin':
        return False
    while not os.path.ismount(folder) and folder.parent != folder:
        folder = folder.parent
    try:
        volume = info(str(folder))
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False  # O diskutil pode não reconhecer volumes de rede.
    return (str(volume.get('FilesystemType', '')).lower() == 'msdos'
            or 'fat32' in str(volume.get('FilesystemName', '')).lower())


def _backup_absent(folder_fd, name):
    try:
        os.stat(name, dir_fd=folder_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ValueError(_BACKUP_EXISTS)


def _backup_names(path, folder_fd):
    exact, short = image_checksum_paths(path)
    for name in (path.name, exact.name, short.name):
        _backup_absent(folder_fd, name)
    if path.name.lower().endswith('.img.gz'):
        # A soma curta não deve mudar o significado de uma imagem já existente.
        _backup_absent(folder_fd, path.stem)


def _backup_space(folder, size, packed):
    free = shutil.disk_usage(folder).free
    if not packed:
        require(free >= GIB + size, 'É preciso espaço para todo o cartão e mais 1 GiB livre.')
        if size >= 2**32:
            require(not _backup_fat(folder), _BACKUP_FAT)
    else:
        require(free >= GIB + 10 * MIB, _BACKUP_SPACE)


def backup_preflight(path, card, volumes):
    path = Path(path)
    packed = path.name.lower().endswith('.img.gz')
    require(path.is_absolute() and (packed or path.suffix.lower() == '.img')
            and len(path.name) > (7 if packed else 4)
            and not re.search(r'[\x00-\x1f]', path.name),
            'Escolhe um novo ficheiro .img ou .img.gz para o backup.')
    _image_size(card['size'])
    ticket = _backup_ticket(path, card, volumes)
    folder = ticket[3]
    check_source_location(folder, volumes)
    require(folder.is_dir() and os.access(folder, os.W_OK | os.X_OK),
            'A pasta de destino não permite gravar o backup.')
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _backup_names(path, fd)
        _backup_space(folder, card['size'], packed)
    finally:
        os.close(fd)
    return ticket


class _BackupFATGuard:
    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        require(self.stream.tell() + len(data) < 2**32, _BACKUP_FAT)
        return self.stream.write(data)

    def flush(self):
        self.stream.flush()


class _BackupOutput:
    def __init__(self, stream, folder, size, packed):
        self.packed = packed
        self.stream, self.folder, self.size = stream, folder, size
        self.done = self.next_check = 0

    def write(self, data):
        checkpoint()
        require(len(data) <= self.size - self.done, _BACKUP_SIZE)
        if self.done + len(data) > self.next_check:
            window = max(8*MIB, len(data))
            reserve = window + 2*MIB if self.packed else min(self.size - self.done, window)
            require(shutil.disk_usage(self.folder).free >= GIB + reserve, _BACKUP_SPACE)
            self.next_check = self.done + 8*MIB
        n = self.stream.write(data)
        require(n == len(data), _BACKUP_SIZE)
        self.done += n
        return n


class _BackupHashReader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, n):
        block = self.stream.read(n)
        self.digest.update(block)
        return block


def _backup_verify(stream, size, packed, expected):
    stream.flush()
    os.fsync(stream.fileno())
    stream.seek(0)
    mark = _mark_tuple(os.fstat(stream.fileno()))
    length = mark[3]
    require(length > 0 and (packed or length == size), _BACKUP_SIZE)
    reader = _BackupHashReader(stream)
    chunks = _image_inflate(reader, length, 'gz') if packed else _image_input(stream, size)
    digest = hashlib.sha256()
    done, last = 0, time.monotonic()
    report('A verificar o backup', .70, csize(size))
    for block in chunks:
        checkpoint()
        done += len(block)
        require(done <= size, _BACKUP_SIZE)
        digest.update(block)
        now = time.monotonic()
        if now - last >= .5 or done == size:
            report('A verificar o backup', .70 + .29 * (done / size), csize(done) + ' de ' + csize(size))
            last = now
    require(done == size, _BACKUP_SIZE)
    require(_mark_tuple(os.fstat(stream.fileno())) == mark, _BACKUP_CHANGED)
    require(digest.hexdigest() == expected, 'O SHA-256 do backup difere do cartão.')
    return reader.digest.hexdigest() if packed else expected, mark


def _backup_publish(fd, tmp, final):
    # Nunca substituir um ficheiro criado entretanto por outra aplicação.
    if sys.platform == 'darwin':
        import ctypes
        move = ctypes.CDLL(None, use_errno=True).renameatx_np
        move.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        if move(fd, os.fsencode(tmp), fd, os.fsencode(final), 0x00000004):  # RENAME_EXCL
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))
    else:
        os.link(tmp, final, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)


def save_backup(path, card, volumes, writer, ticket):
    """Relê a imagem gravada e publica as somas antes de tornar a imagem visível."""
    import gzip
    import secrets
    path = Path(path)
    packed = path.name.lower().endswith('.img.gz')
    size = card['size']
    require(_backup_ticket(path, card, volumes) == ticket, _BACKUP_DIR)
    folder = ticket[3]
    _backup_space(folder, size, packed)
    checkpoint()
    with contextlib.ExitStack() as stack:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, fd)
        opened = os.fstat(fd)
        require((opened.st_dev, opened.st_ino) == ticket[-2:], _BACKUP_DIR)
        _backup_names(path, fd)
        staged, published, sums = [], [], {}

        def create(name):
            tmp = '.sdstudio-' + secrets.token_hex(16) + '.partial'
            raw = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            stream = stack.enter_context(os.fdopen(raw, 'w+b', buffering=_ms_chunk))
            staged.append((tmp, name, stream))
            return stream

        def ours(name, stream):
            try:
                return os.path.samestat(os.stat(name, dir_fd=fd, follow_symlinks=False), os.fstat(stream.fileno()))
            except FileNotFoundError:
                return False

        def remove(name, stream):
            with contextlib.suppress(OSError):
                if ours(name, stream):
                    os.unlink(name, dir_fd=fd)

        def sidecar(target, digest):
            stream = create(target.name)
            sums[target.name] = (digest + '\n').encode('ascii')
            stream.write(sums[target.name])
            stream.flush()
            os.fsync(stream.fileno())

        try:
            image = create(path.name)
            sink = _BackupFATGuard(image) if packed and size >= 2**31 and _backup_fat(folder) else image
            with (gzip.GzipFile(filename='', mode='wb', fileobj=sink, compresslevel=1, mtime=0)
                  if packed else contextlib.nullcontext(image)) as out:
                dest = _BackupOutput(out, folder, size, packed)
                expected = writer(dest)
                require(dest.done == size, _BACKUP_SIZE)
            checkpoint()
            stored, mark = _backup_verify(image, size, packed, expected)
            checkpoint()
            exact, short = image_checksum_paths(path)
            sidecar(exact, stored)
            if packed:
                sidecar(short, expected)
            require(_backup_ticket(path, card, volumes) == ticket, _BACKUP_DIR)
            _backup_names(path, fd)
            for tmp, final, stream in reversed(staged):
                checkpoint()
                require(ours(tmp, stream), _BACKUP_CHANGED)
                if stream is image:
                    require(_mark_tuple(os.fstat(image.fileno())) == mark, _BACKUP_CHANGED)
                try:
                    _backup_publish(fd, tmp, final)
                except FileExistsError:
                    raise ValueError(_BACKUP_EXISTS) from None
                published.append((final, stream))
            _backup_absent(fd, path.stem if packed else short.name)
            require(_backup_ticket(path, card, volumes) == ticket, _BACKUP_DIR)
            # Publicar muda o ctime. Confirma os restantes dados da imagem e
            # relê as somas pelos descritores originais, mesmo após uma alteração no mesmo inode.
            for name, stream in published:
                if stream is image:
                    require(_mark_tuple(os.fstat(stream.fileno()))[:-1] == mark[:-1], _BACKUP_CHANGED)
                else:
                    digest = sums[name]
                    require(os.pread(stream.fileno(), len(digest) + 1, 0) == digest, _BACKUP_CHANGED)
            require(all(ours(name, stream) for name, stream in published), _BACKUP_CHANGED)
            return expected
        except BaseException:
            for final, stream in reversed(published):
                remove(final, stream)
            raise
        finally:
            for tmp, _, stream in staged:
                remove(tmp, stream)


# Clonagem de ficheiros. O motor só consulta o volume de origem já montado
# pelo macOS. Nunca monta, desmonta, formata ou abre esse cartão para escrita.
_CLONE_VOLUMES = Path('/Volumes')
_CLONE_CHANGED = 'O ponto de montagem mudou. Operação interrompida.'
_CLONE_INVALID = 'Não foi possível confirmar a partição de dados.'


def _clone_mount(card, row, volumes):
    mounted = [v for v in volumes if v.get('MountPoint')]
    require(card.get('readOnly') is True and len(mounted) == 1, _CLONE_INVALID)
    part = mounted[0]
    root = Path(part['MountPoint'])
    require(part.get('ParentWholeDisk') == card['disk'] and not part.get('WholeDisk')
            and (part.get('FilesystemType') or '').casefold() in ('exfat','msdos','fat','fat16','fat32')
            and root.parent == _CLONE_VOLUMES and root.resolve(strict=True) == root
            and os.path.ismount(root), _CLONE_INVALID)
    # O sufixo de um ponto de montagem (p. ex. MiSTer_Data 1) não identifica o cartão.
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        pinned = os.fstat(fd)
        live = info(root)
        require(live.get('DeviceIdentifier') == part['DeviceIdentifier']
                and live.get('ParentWholeDisk') == card['disk']
                and live.get('MountPoint') == str(root)
                and live.get('VolumeUUID') == part.get('VolumeUUID'), _CLONE_CHANGED)
        for rel in _ms_required:
            with _file_at(fd, rel) as stream:
                require(os.fstat(stream.fileno()).st_size > 0,
                        'Faltam ficheiros de arranque ou estão vazios.')
        require(os.path.samestat(pinned, os.stat(root, follow_symlinks=False)), _CLONE_CHANGED)
    finally:
        os.close(fd)
    stamp = (row['id'], part['DeviceIdentifier'], part.get('VolumeUUID'),
             pinned.st_dev, pinned.st_ino)
    return dict(card, _clone=stamp), root


def clone_cards(exclude=()):
    rows = plistlib.loads(launch(DU, 'list', '-plist', 'physical'))['AllDisksAndPartitions']
    sources, targets = [], []
    for record in rows:
        disk = record.get('DeviceIdentifier', '')
        if disk in exclude:
            continue
        try:
            card, row, volumes = snapshot(disk, reading=True)
            _clone_mount(card, row, volumes)
            sources.append(dict(row, bytes=card['size']))
        except (OSError, ValueError, KeyError, RuntimeError):
            pass
        # Uma origem protegida contra escrita não pode herdar a função de destino.
        try:
            card, row, _ = snapshot(disk)
            targets.append(dict(row, bytes=card['size']))
        except (OSError, ValueError, KeyError):
            pass
    return sources, targets


def clone_pair(src_disk, src_cid, dst_disk, dst_cid):
    # Os IDs para leitura e para escrita são diferentes mesmo no mesmo disco.
    conflict = 'A origem e o destino não podem estar no mesmo cartão.'
    require(src_disk != dst_disk and src_cid != dst_cid, conflict)
    target, _, volumes = select(dst_disk, dst_cid)
    source, root = _clone_mount(*select_backup(src_disk, src_cid))
    require(source['disk'] != target['disk'] and source['service'] != target['service']
            and source['port'] != target['port'], conflict)
    check_source_location(root, volumes)
    return source, target, root


def clone_source_guard(card, root):
    # Reconfirma o suporte físico, a partição e o diretório de montagem.
    require(card.get('_clone') and card.get('readOnly') is True, _CLONE_CHANGED)
    live, path = _clone_mount(*select_backup(card['disk'], card['_clone'][0]))
    require(card == live and path == root, _CLONE_CHANGED)


def main():
    op,*args=sys.argv[1:]
    require(os.geteuid()!=0,'Abre a aplicação com a tua conta normal do Mac.')
    if op=='studio' and len(args)==1:
        global _startup_digest
        _startup_digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        require(_startup_digest==args[0],'O motor de preparação mudou.')
        _setup_native()
        studio_session()
    else: raise ValueError('Operação inválida.')

if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: sys.exit(130)
    except Exception as e:
        emit('error',phase='Operação interrompida',detail=(str(e) or type(e).__name__)[:800])
        sys.exit(1)
