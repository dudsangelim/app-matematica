"""Records the voice of Papai Noel for papai-noel/ (the Christmas phone call).

Reads papai-noel/falas.json and writes papai-noel/audio/santa-<v>.mp3 (every line as a small MP3 of its own, one after the other)
plus papai-noel/audio/santa-<v>.json saying where each line starts. The voice is Kokoro's pm_santa (open weights, Apache 2.0),
made here on the computer: nothing is sent anywhere.

With --pessoal FILE it also writes papai-noel/audio/pessoal-<v>.bin: the lines that name the child and the family, encrypted with
AES-GCM. FILE is kept outside the repository ({"nome": ..., "falas": {key: text}, "chave": base64url key}); the page reads the pack
only with the key from the setup link (#k=...), so the public site never shows who the call is for.

    python tools/papai-noel/gerar.py --modelos DIR [--pessoal FILE]

Needs the same packages as tools/vozes (kokoro-onnx, misaki, numpy, soundfile), ffmpeg with librubberband and libmp3lame,
and the cryptography package for --pessoal.
"""
import argparse, base64, hashlib, json, os, secrets, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
import importlib.util  # noqa: E402
import soundfile as sf  # noqa: E402
_spec = importlib.util.spec_from_file_location('vozes_gerar', os.path.join(ROOT, 'tools', 'vozes', 'gerar.py'))
_vz = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_vz)
Voice, tidy, mp3, SR = _vz.Voice, _vz.tidy, _vz.mp3, _vz.SR   # the character voices' recorder: same model, same loudness

V = 'v1'   # bump when lines change, so the offline cache of the site fetches the new files
OUT = os.path.join(ROOT, 'papai-noel', 'audio')
SANTA = dict(v='pm_santa', s=0.88, st=-1.5, f=-0.6)   # slow, deep and warm
SAY = {'Ho, ho, ho': 'Rô, rô, rô', 'Mbappé': 'Embapê', 'Champions': 'Tchêmpions', 'Neymar': 'Nêimar', 'Messi': 'Méssi',
       'drone': 'drôni', 'drones': 'drônis'}


def spoken(t):
    for a, b in SAY.items(): t = t.replace(a, b)
    return t


def record(lines, voice, cache, models):
    out = {}
    for k, text in lines.items():
        s = spoken(text)
        h = hashlib.sha1(json.dumps([SANTA, s], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        wav = os.path.join(cache, h + '.wav')
        if not os.path.exists(wav):
            voice[0] = voice[0] or Voice(models)
            sf.write(wav, tidy(voice[0].say(s, SANTA)), SR, subtype='FLOAT')
        a, _ = sf.read(wav, dtype='float32')
        out[k] = (text, mp3(a), round(len(a) / SR, 2), wav)
    return out


def pack(rec):
    blob = bytearray(); index = {}
    for k, (text, b, dur, _) in rec.items():
        index[k] = [len(blob), len(b), dur, text]; blob += b
    return index, bytes(blob)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--modelos', default=os.path.join(ROOT, 'tools', 'vozes', '.modelos'))
    ap.add_argument('--pessoal')
    o = ap.parse_args()
    cache = os.path.join(HERE, '.cache'); os.makedirs(cache, exist_ok=True); os.makedirs(OUT, exist_ok=True)
    voice = [None]
    falas = json.load(open(os.path.join(ROOT, 'papai-noel', 'falas.json'), encoding='utf-8'))
    index, blob = pack(record(falas, voice, cache, o.modelos))
    open(os.path.join(OUT, f'santa-{V}.mp3'), 'wb').write(blob)
    json.dump({'v': V, 'l': index}, open(os.path.join(OUT, f'santa-{V}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'geral: {len(index)} falas, {sum(x[2] for x in index.values()):.0f} s, {len(blob) / 1024:.0f} KB')
    if o.pessoal:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        p = json.load(open(o.pessoal, encoding='utf-8'))
        if not p.get('chave'):
            p['chave'] = base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip('=')
            json.dump(p, open(o.pessoal, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        key = base64.urlsafe_b64decode(p['chave'] + '=' * (-len(p['chave']) % 4))
        pi, pb = pack(record(p['falas'], voice, cache, o.modelos))
        head = json.dumps({'nome': p.get('nome', ''), 'l': pi}, ensure_ascii=False).encode()
        plain = struct.pack('>I', len(head)) + head + pb
        iv = secrets.token_bytes(12)
        open(os.path.join(OUT, f'pessoal-{V}.bin'), 'wb').write(iv + AESGCM(key).encrypt(iv, plain, None))
        print(f'pessoal: {len(pi)} falas, {len(pb) / 1024:.0f} KB, chave em {o.pessoal}')


if __name__ == '__main__':
    main()
