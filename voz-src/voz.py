"""Voz do Nino para o app EducFin (Kokoro, Apache-2.0, voz "santa").
gen  <lang> <shard> <nshards>  -> out/<lang>/<chave>.ogg  (uma frase por arquivo)
pack                            -> voz/<lang>/<aula>.bin   (um pacote pequeno por aula)
A chave é a mesma que o app calcula (dois FNV-1a de 32 bits em base 36)."""
import json, os, re, sys, subprocess, struct, time
SEGS = json.load(open(os.path.join(os.path.dirname(__file__), 'segs.json'), encoding='utf8'))
VOICE = {'pt-BR': ('pm_santa', 'pt-br'), 'es': ('em_santa', 'es')}
def fnv(t, h):
    for ch in t:
        h ^= ord(ch); h = (h * 16777619) & 0xffffffff
    return h
def b36(n):
    s = '0123456789abcdefghijklmnopqrstuvwxyz'; o = ''
    while True:
        n, r = divmod(n, 36); o = s[r] + o
        if n == 0: return o
def key(t): return b36(fnv(t, 2166136261)) + b36(fnv(t, 3735928559))
def knorm(t):  # igual ao keyNorm do app: ignora separador de milhar e tipo de espaço
    t = re.sub(r'(\d)[.,\s\u00a0\u202f](?=\d{3}(?!\d))', r'\1', t)
    return re.sub(r'[\s\u00a0\u202f]+', ' ', t).strip()
def nkey(t): return key(knorm(t))
KEEP = {'CETES', 'UDIS', 'ANSES', 'LECAP', 'SEDESA', 'BADLAR', 'TAMAR', 'SOFR', 'FOMO', 'IPCA', 'SELIC', 'PIX', 'OK', 'RIF', 'RUC', 'NIT', 'RUS', 'DNIT', 'SAT', 'SAR', 'FEL', 'ROP', 'IESS', 'ONAT', 'DIDA', 'IVU', 'DUI', 'DACO', 'OCIF', 'SURI', 'SIN', 'FOPA'}
def norm(t, lang):
    pt = lang == 'pt-BR'
    t = t.replace('\u00a0', ' ').replace('\u202f', ' ')
    num = lambda s: re.sub(r'[.,](?=\d{3}\b)', '', s)
    base = {'R$': 'reais', 'US$': 'dólares', '$': ''} if pt else {'R$': 'reales', 'US$': 'dólares', '$': 'pesos', 'RD$': 'pesos', 'C$': 'córdobas', 'S/': 'soles', 'Bs': 'bolivianos', '₲': 'guaraníes', '₡': 'colones', 'Q': 'quetzales', 'L': 'lempiras'}
    def money(m):
        c = base.get(m.group(1), ''); big = m.group(3) or ''
        return num(m.group(2)) + big + ((' de ' if big else ' ') + c if c else '')
    t = re.sub(r'(?<![A-Za-z])(RD\$|US\$|R\$|C\$|S/|Bs|₲|₡|Q|L|\$)\s?(\d+(?:[.,]\d+)*)( millones| mil millones)?', money, t)
    t = re.sub(r'(\d+(?:[.,]\d+)*)\s?€', lambda m: num(m.group(1)) + ' euros', t)
    t = re.sub(r'\b(\d{1,3}(?:[.,]\d{3})+)\b', lambda m: num(m.group(1)), t)
    t = t.replace('%', ' por cento' if pt else ' por ciento')
    t = t.replace('−', ' menos ').replace(' + ', ' mais ' if pt else ' más ')
    t = t.replace(' = ', ' é igual a ' if pt else ' es igual a ').replace('÷', ' dividido por ')
    t = re.sub(r'\b([A-Z]{2,4})\b', lambda m: m.group(1) if m.group(1) in KEEP else ' '.join(m.group(1)), t)
    return re.sub(r'\s{2,}', ' ', t).strip()
def gen(lang, shard, n):
    from kokoro_onnx import Kokoro
    allt = sorted({s for v in SEGS[lang].values() for s in v})
    mine = [t for i, t in enumerate(allt) if i % n == shard]
    out = os.path.join('out', lang); os.makedirs(out, exist_ok=True)
    k = Kokoro('kokoro-v1.0.onnx', 'voices-v1.0.bin'); v, l = VOICE[lang]; t0 = time.time()
    for i, t in enumerate(mine):
        f = os.path.join(out, key(t) + '.ogg')
        if os.path.exists(f): continue
        a, sr = k.create(norm(t, lang), voice=v, speed=1.0, lang=l)
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '1', '-i', '-',
                        '-af', 'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,apad=pad_dur=0.25',
                        '-c:a', 'libopus', '-b:a', '22k', '-application', 'voip', f], input=a.astype('float32').tobytes(), check=True)
        if i % 50 == 0: print(lang, shard, i, len(mine), round(time.time() - t0), flush=True)
    print('done', lang, shard, len(mine))
def pack():
    tot = 0; miss = 0
    for lang in SEGS:
        d = os.path.join('voz', lang); os.makedirs(d, exist_ok=True)
        for p, segs in SEGS[lang].items():
            idx, data = {}, bytearray()
            for t in segs:
                f = os.path.join('out', lang, key(t) + '.ogg')
                if not os.path.exists(f): miss += 1; continue
                k2 = nkey(t)
                if k2 in idx: continue
                b = open(f, 'rb').read(); idx[k2] = [len(data), len(b)]; data += b
            h = json.dumps(idx, separators=(',', ':')).encode()
            blob = struct.pack('<I', len(h)) + h + bytes(data)
            open(os.path.join(d, p + '.bin'), 'wb').write(blob); tot += len(blob)
    print('packed MB', round(tot / 1e6, 1), 'missing', miss)
if __name__ == '__main__':
    if sys.argv[1] == 'gen': gen(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    else: pack()
