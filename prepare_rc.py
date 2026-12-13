"""Only run in a temporary build directory. Do not export machine-specific exclusions."""
import ast
import hashlib
from pathlib import Path
import re


def prepare(project, home):
    engine = project/'tools.py'
    seal = project/'Seal.swift'
    original = engine.read_bytes()
    expected = 'enum EngineSeal { static let sha256 = "' + hashlib.sha256(original).hexdigest() + '" }\n'
    if seal.read_text() != expected:
        raise ValueError('A assinatura do motor não coincide com a do projeto.')
    patterns = set()
    candidates = [home/'Developer'/'MiSTerSD-Production'/'tools.py']
    # Preserve protections after changing from the old app name to V2.
    for name in ('MiSTer SDCard Studio.app','MiSTer SDCard Studio V2.app'):
        installed = home/'Applications'/name
        if installed.exists() or installed.is_symlink():
            candidates.append(installed/'Contents'/'Resources'/'tools.py')
            if not candidates[-1].is_file():
                raise ValueError('Não foi possível verificar as exclusões da aplicação instalada.')
    for source in candidates:
        if not source.exists():
            continue
        statements = ast.parse(source.read_bytes()).body
        assignments = [s.value for s in statements if isinstance(s,ast.Assign) and
                       any(isinstance(t,ast.Name) and t.id=='DENIED_HASHES' for t in s.targets)]
        if len(assignments)!=1:
            raise ValueError('Não foi possível confirmar as exclusões locais.')
        items = ast.literal_eval(assignments[0])
        if not isinstance(items,(list,set,tuple)) or not all(
                isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) for x in items):
            raise ValueError('Formato inesperado nas exclusões locais.')
        patterns.update(items)
    markers = re.findall(rb'^DENIED_HASHES = \[.*?\]$', original, flags=re.MULTILINE)
    if len(markers) != 1:
        raise ValueError('A lista de exclusões de origem não corresponde à RC2.')
    marker = markers[0]
    prior = ast.literal_eval(marker.decode('ascii').split(' = ',1)[1])
    if not all(isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) for x in prior):
        raise ValueError('Exclusões inválidas na cópia do motor.')
    if patterns.difference(prior):
        patterns.update(prior)
        data = original.replace(marker, ('DENIED_HASHES = '+repr(sorted(patterns))).encode('ascii'))
        engine.write_bytes(data)
        seal.write_text(expected.replace(hashlib.sha256(original).hexdigest(), hashlib.sha256(data).hexdigest()))


if __name__ == '__main__':
    import sys
    if len(sys.argv)!=2 or Path(sys.argv[1]).resolve()==Path(__file__).resolve().parent:
        raise SystemExit('Usa Validar-e-Instalar.command para criar uma compilação temporária.')
    prepare(Path(sys.argv[1]),Path.home())
