"""
Entrena un modelo openWakeWord propio para "Jarvis" dicho en español (sigue la receta oficial de openWakeWord:
voces sintéticas + aumentos de audio + 2000 horas de audio negativo ACAV100M), adaptada para que corra en Windows.

    python entrenar_wakeword.py            (todo: unos 30-60 min; solo la primera vez descarga ~17,9 GB)
    python entrenar_wakeword.py --pasos 3  (rehace solo el paso 3 en adelante)

Pasos (cada uno guarda su resultado en modelos/wakeword/trabajo y se salta si ya está hecho):
  1. Datos: características negativas ACAV100M (17,3 GB), set de validación (185 MB), respuestas de sala MIT (9 MB) y
     voces Piper en español (390 MB). Todo en modelos/wakeword.
  2. Voces sintéticas: miles de "Jarvis" / "oye Jarvis" con 9 voces Piper en español y mezclas aleatorias de las 54
     voces de Kokoro (pronunciación española y algunas inglesas), más frases parecidas que NO deben activarlo
     ("Javier", "jardín", "Harvey", "servicio"…).
  3. Aumentos: eco de distintas salas, ruido, volumen, ecualización y tono; cada clip queda en una ventana de 2 s.
  4. Características: el mismo extractor que usa openWakeWord al escuchar (melspectrograma + embeddings).
  5. Entrenamiento: red pequeña (igual a la oficial) en la tarjeta de video, con negativos ACAV100M y las frases
     parecidas; se mide en 10,7 horas de audio de validación cuántas activaciones falsas por hora tendría.
  6. Exporta modelos/wakeword/jarvis_es.onnx y un informe (informe.json).

Límite honesto: los "Jarvis" de entrenamiento son voces sintéticas. Funciona bien para la mayoría de voces, pero si
a ti no te reconoce, sube la sensibilidad o vuelve al detector "Jarvis" con Whisper (Ajustes → Cómo llamarlo).
"""

import argparse
import glob
import json
import os
import random
import sys
import time
import wave

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
WW = os.path.join(BASE, "modelos", "wakeword")
DATOS = os.path.join(WW, "datos")
TRABAJO = os.path.join(WW, "trabajo")
SALIDA = os.path.join(WW, "jarvis_es.onnx")
INFORME = os.path.join(WW, "informe.json")
SR, LARGO = 16000, 32000                         # ventanas de 2 s -> 16 cuadros de embedding
HF = "https://huggingface.co/datasets/davidscripka/"
DESCARGAS = {
    "openwakeword_features_ACAV100M_2000_hrs_16bit.npy": HF + "openwakeword_features/resolve/main/"
                                                         "openwakeword_features_ACAV100M_2000_hrs_16bit.npy",
    "validation_set_features.npy": HF + "openwakeword_features/resolve/main/validation_set_features.npy",
}
VOCES_PIPER = ["es_ES/sharvard/medium/es_ES-sharvard-medium", "es_ES/carlfm/x_low/es_ES-carlfm-x_low",
               "es_ES/mls_10246/low/es_ES-mls_10246-low", "es_ES/mls_9972/low/es_ES-mls_9972-low",
               "es_MX/ald/medium/es_MX-ald-medium", "es_AR/daniela/high/es_AR-daniela-high"]

POSITIVAS = ["Jarvis", "Jarvis.", "Jarvis,", "¡Jarvis!", "¿Jarvis?", "Jarvis...", "Oye Jarvis", "Oye, Jarvis",
             "Hola Jarvis", "Hey Jarvis", "Ey Jarvis", "Yarvis", "Oye Yarvis", "Járvis"]
PARECIDAS = ["Javier", "jardín", "jarabe", "Harvey", "Marvin", "Travis", "Elvis", "servicio", "parvis", "arvejas",
             "Jairo", "jarra", "Chávez", "Gervasio", "jarrón", "garbanzo", "Darwin", "Charlie", "Marcos", "Jaime",
             "Jarvi", "Jar", "vis", "Arvi", "Járcor", "Davis", "Mavis", "Avis", "Jorge", "Jessica", "Julio",
             "Yaris", "Paris", "Garbis", "barniz", "Cervantes", "Hermes", "Jarabe de miel", "ya vi", "ya fui",
             "harvard", "Jaramillo", "Javi", "Jarocho", "Narváez", "pasillo", "jabón", "Jalisco", "Jacinto", "Valdivia"]
FRASES = ["¿Qué hora es?", "Pásame el control", "Vamos a comer", "Mañana tengo clase", "Ya voy, ya voy",
          "No sé dónde dejé las llaves", "¿Viste el partido de ayer?", "Hace mucho frío hoy", "Apaga la luz",
          "Esa canción me gusta", "¿Cuánto cuesta?", "Llámame más tarde", "El servicio estuvo bueno",
          "Javier llegó temprano", "El jardín está bonito", "Ya vi la película", "Harvey es mi vecino",
          "Hay que comprar arvejas", "¿Dónde está Travis?", "Pon música", "Necesito un café",
          "La reunión es a las tres", "Mira ese carro", "Te quiero mucho", "Vamos al parque", "Qué rico",
          "Hola, ¿cómo estás?", "Buenas noches a todos", "Gracias por venir", "Abre la puerta", "Ay, no",
          "¿Quién es?", "Está lloviendo", "Ya llegué", "Dale, listo", "Qué pena contigo", "Claro que sí",
          "El jarabe para la tos", "Jairo viene mañana", "Elvis Presley", "El parque de diversiones"]


def log(t):
    print(f"[{time.strftime('%H:%M:%S')}] {t}", flush=True)


def guardar_wav(ruta, audio_i16):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.asarray(audio_i16, np.int16).tobytes())


def leer_wav(ruta):
    """-> (float32 en [-1, 1], mono; frecuencia). Acepta PCM de 8, 16, 24 y 32 bits."""
    with wave.open(ruta, "rb") as w:
        ancho, canales, sr = w.getsampwidth(), w.getnchannels(), w.getframerate()
        crudo = w.readframes(w.getnframes())
    if ancho == 3:
        b = np.frombuffer(crudo, np.uint8).reshape(-1, 3)
        a = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        a = np.where(a >= 1 << 23, a - (1 << 24), a) / float(1 << 23)
    else:
        tipo = {1: np.uint8, 2: np.int16, 4: np.int32}[ancho]
        a = np.frombuffer(crudo, tipo).astype(np.float32)
        a = (a - 128) / 128 if ancho == 1 else a / float(2 ** (8 * ancho - 1))
    if canales > 1:
        a = a.reshape(-1, canales).mean(axis=1)
    return a.astype(np.float32), sr


def a16k(audio, sr):
    from scipy.signal import resample_poly
    a = np.asarray(audio, np.float32)
    if np.abs(a).max(initial=0) > 2:
        a = a / 32768.0
    if sr != SR:
        g = np.gcd(SR, sr)
        a = resample_poly(a, SR // g, sr // g)
    return a.astype(np.float32)


# =============================================================================
# 1. DATOS
# =============================================================================
def descargar(url, destino):
    import requests
    if os.path.exists(destino):
        return
    tmp = destino + ".parcial"
    hecho = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    with requests.get(url, stream=True, timeout=60, headers={"Range": f"bytes={hecho}-"} if hecho else {}) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0)) + hecho
        with open(tmp, "ab" if hecho else "wb") as f:
            for trozo in r.iter_content(8 << 20):
                f.write(trozo)
                hecho += len(trozo)
                if hecho % (1 << 30) < (8 << 20):
                    log(f"  {os.path.basename(destino)}: {hecho / 2**30:.1f} de {total / 2**30:.1f} GB")
    os.replace(tmp, destino)


def paso_datos():
    import requests
    os.makedirs(os.path.join(DATOS, "rir"), exist_ok=True)
    for nombre, url in DESCARGAS.items():
        descargar(url, os.path.join(DATOS, nombre))
    if len(glob.glob(os.path.join(DATOS, "rir", "*.wav"))) < 200:
        lista = requests.get("https://huggingface.co/api/datasets/davidscripka/MIT_environmental_impulse_responses/"
                             "tree/main/16khz", timeout=30).json()
        for x in lista:
            descargar(HF + "MIT_environmental_impulse_responses/resolve/main/" + x["path"],
                      os.path.join(DATOS, "rir", os.path.basename(x["path"])))
    d = os.path.join(WW, "voces_piper")
    os.makedirs(d, exist_ok=True)
    for v in VOCES_PIPER:
        for ext in (".onnx", ".onnx.json"):
            descargar(f"https://huggingface.co/rhasspy/piper-voices/resolve/main/es/{v}{ext}",
                      os.path.join(d, os.path.basename(v) + ext))
    log("Datos listos.")


# =============================================================================
# 2. VOCES SINTÉTICAS
# =============================================================================
def _voces_piper():
    rutas = sorted(glob.glob(os.path.join(WW, "voces_piper", "*.onnx")))
    rutas += [p for p in (os.path.join(BASE, "voces", "es_MX-claude-high.onnx"),
                          os.path.join(BASE, "modelos", "pruebas_voz", "es_ES-davefx-medium.onnx")) if os.path.exists(p)]
    return rutas


def paso_voces(n_pos=6000, n_neg=5000, n_val=600):
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    import voz_natural
    rnd = random.Random(7)
    salida = {c: os.path.join(TRABAJO, "clips", c) for c in ("pos", "neg", "val")}
    for d in salida.values():
        os.makedirs(d, exist_ok=True)
    k = voz_natural.cargar()
    nombres = sorted(k.voices.keys()) if hasattr(k, "voices") else sorted(k.get_voices())
    estilos = {n: k.get_voice_style(n) for n in nombres}
    val_voces = set(rnd.sample(nombres, 6))                    # voces que el modelo NUNCA ve al entrenar
    tren_voces = [n for n in nombres if n not in val_voces]
    piper = [(p, PiperVoice.load(p)) for p in _voces_piper()]
    val_piper = [x for x in piper if "daniela" in x[0]] or piper[-1:]
    tren_piper = [x for x in piper if x not in val_piper]

    def kokoro(texto, voces):
        a, b = rnd.sample(voces, 2)
        w = rnd.random()
        estilo = (estilos[a] * w + estilos[b] * (1 - w)).astype(np.float32)
        lang = "es" if rnd.random() < 0.85 else "en-us"        # algunos lo dicen "a la inglesa"
        audio, sr = k.create(texto, voice=estilo, speed=rnd.uniform(0.8, 1.25), lang=lang)
        return a16k(audio, sr)

    def con_piper(texto, voces):
        ruta, v = rnd.choice(voces)
        spk = rnd.randrange(v.config.num_speakers) if v.config.num_speakers > 1 else None
        cfg = SynthesisConfig(speaker_id=spk, length_scale=rnd.uniform(0.75, 1.3), noise_scale=rnd.uniform(0.4, 1.0),
                              noise_w_scale=rnd.uniform(0.5, 1.1))
        partes, sr = [], 22050
        for c in v.synthesize(texto, syn_config=cfg):
            partes.append(c.audio_int16_array)
            sr = c.sample_rate
        return a16k(np.concatenate(partes), sr) if partes else np.zeros(0, np.float32)

    def generar(carpeta, n, textos, kv, pv):
        hechos = len(glob.glob(os.path.join(carpeta, "*.wav")))
        t0 = time.time()
        for i in range(hechos, n):
            texto = rnd.choice(textos)
            try:
                a = kokoro(texto, kv) if rnd.random() < 0.5 else con_piper(texto, pv)
            except Exception as e:
                log(f"  (salto «{texto}»: {e})")
                continue
            if a.size < SR * 0.2 or a.size > LARGO:
                continue
            guardar_wav(os.path.join(carpeta, f"{i:06d}.wav"), np.clip(a * 32767, -32768, 32767))
            if i % 500 == 0:
                log(f"  {os.path.basename(carpeta)}: {i}/{n} ({(time.time() - t0) / max(1, i - hechos + 1):.2f} s c/u)")

    log("Generando «Jarvis» con voces sintéticas…")
    generar(salida["pos"], n_pos, POSITIVAS, tren_voces, tren_piper)
    generar(salida["val"], n_val, POSITIVAS, sorted(val_voces), val_piper)
    log("Generando frases parecidas que NO deben activarlo…")
    generar(salida["neg"], n_neg, PARECIDAS + FRASES, nombres, piper)
    json.dump({"voces_validacion": sorted(val_voces), "piper_validacion": [p for p, _ in val_piper]},
              open(os.path.join(TRABAJO, "voces.json"), "w"), indent=1)
    log("Voces listas.")


# =============================================================================
# 3-4. AUMENTOS Y CARACTERÍSTICAS
# =============================================================================
class Aumentos:
    def __init__(self, seed):
        self.rnd = np.random.default_rng(seed)
        self.rirs = [a16k(*leer_wav(p)) for p in sorted(glob.glob(os.path.join(DATOS, "rir", "*.wav")))]
        self.fondo = []                                        # habla de fondo (frases negativas)

    def ruido_color(self, n):
        blanco = self.rnd.standard_normal(n)
        f = np.fft.rfft(blanco)
        exp = self.rnd.uniform(-1, 2)                          # violeta..azul..blanco..rosa..café
        f /= np.maximum(np.arange(1, f.size + 1), 1) ** (exp / 2)
        r = np.fft.irfft(f, n)
        return (r / (np.abs(r).max() + 1e-9)).astype(np.float32)

    def aplicar(self, a, final_aleatorio=True):
        from scipy.signal import fftconvolve, lfilter, resample_poly
        r = self.rnd
        if r.random() < 0.25:                                  # tono ±2 semitonos
            fac = 2 ** (r.uniform(-2, 2) / 12)
            a = resample_poly(a, 100, int(100 * fac)).astype(np.float32)
        if r.random() < 0.25:                                  # ecualización simple (realce/corte de graves)
            alfa = r.uniform(0.6, 0.97)
            a = lfilter([1, -alfa], [1], a) if r.random() < 0.5 else lfilter([1 - alfa], [1, -alfa], a)
        if r.random() < 0.5 and self.rirs:                     # eco de una sala real
            rir = self.rirs[r.integers(len(self.rirs))]
            a = fftconvolve(a, rir)[: a.size + SR // 4]
        a = a[: LARGO]
        x = np.zeros(LARGO, np.float32)                        # la palabra termina cerca del final de la ventana
        fin = LARGO - (int(r.integers(0, int(0.2 * SR))) if final_aleatorio else 0)
        ini = max(0, fin - a.size)
        x[ini:fin] = a[a.size - (fin - ini):]
        x /= np.abs(x).max() + 1e-9
        x *= r.uniform(0.1, 0.9)                               # volumen
        if r.random() < 0.75:                                  # ruido de fondo / otra voz
            snr = r.uniform(3, 30)
            ruido = self.ruido_color(LARGO)
            if self.fondo and r.random() < 0.4:
                ruido = self.fondo[r.integers(len(self.fondo))]
                ruido = np.resize(ruido, LARGO) / (np.abs(ruido).max() + 1e-9)
            p_s = np.mean(x ** 2) + 1e-9
            p_n = np.mean(ruido ** 2) + 1e-9
            x = x + ruido * np.sqrt(p_s / (p_n * 10 ** (snr / 10)))
        if r.random() < 0.2:                                   # distorsión leve (micrófonos baratos)
            x = np.tanh(x * r.uniform(1, 3)) / np.tanh(r.uniform(1, 3))
        return np.clip(x * 32767, -32768, 32767).astype(np.int16)


def paso_caracteristicas(repeticiones={"pos": 2, "neg": 1, "val": 1}):
    from openwakeword.utils import AudioFeatures
    feats = AudioFeatures(inference_framework="onnx")
    aum = Aumentos(11)
    aum.fondo = [a16k(*leer_wav(p)) for p in sorted(glob.glob(os.path.join(TRABAJO, "clips", "neg", "*.wav")))[:800]]
    for clase, rep in repeticiones.items():
        destino = os.path.join(TRABAJO, f"feat_{clase}.npy")
        if os.path.exists(destino):
            continue
        rutas = sorted(glob.glob(os.path.join(TRABAJO, "clips", clase, "*.wav")))
        log(f"Aumentando y extrayendo características: {clase} ({len(rutas)} clips × {rep})…")
        salida = []
        for _ in range(rep):
            for i in range(0, len(rutas), 512):
                lote = np.stack([aum.aplicar(a16k(*leer_wav(p))) for p in rutas[i:i + 512]])
                salida.append(feats.embed_clips(lote, batch_size=128, ncpu=max(1, os.cpu_count() // 2)))
        x = np.concatenate(salida).astype(np.float16)
        np.save(destino, x)
        log(f"  {clase}: {x.shape}")


# =============================================================================
# 5-6. ENTRENAMIENTO Y EXPORTACIÓN
# =============================================================================
def _modelo(torch):
    nn = torch.nn

    class Bloque(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.l, self.n, self.r = nn.Linear(d, d), nn.LayerNorm(d), nn.ReLU()

        def forward(self, x):
            return self.r(self.n(self.l(x)))

    class Red(nn.Module):                                     # misma arquitectura que la "dnn" oficial
        def __init__(self, d=32, bloques=1):
            super().__init__()
            self.f = nn.Flatten()
            self.l1, self.n1, self.r1 = nn.Linear(16 * 96, d), nn.LayerNorm(d), nn.ReLU()
            self.bloques = nn.ModuleList([Bloque(d) for _ in range(bloques)])
            self.sal, self.sig = nn.Linear(d, 1), nn.Sigmoid()

        def forward(self, x):
            x = self.r1(self.n1(self.l1(self.f(x))))
            for b in self.bloques:
                x = b(x)
            return self.sig(self.sal(x))
    return Red()


def falsos_por_hora(predecir, val, umbral):
    """Activaciones falsas por hora en el audio de validación (ventanas de 16 cuadros, paso 1 = 80 ms)."""
    import torch
    n = val.shape[0] - 16
    idx = np.arange(16)[None, :] + np.arange(0, n)[:, None]
    activ, ultimo = 0, -100
    puntajes = []
    for i in range(0, n, 20000):
        puntajes.append(predecir(torch.from_numpy(val[idx[i:i + 20000]].astype(np.float32))))
    p = np.concatenate(puntajes)
    for j in np.flatnonzero(p >= umbral):
        if j - ultimo > 15:                                    # una activación cuenta una vez (1,2 s de espera)
            activ += 1
        ultimo = j
    horas = n * 0.08 / 3600
    return activ / horas, p


def paso_entrenar(pasos=20000, lote=512):
    import torch
    disp = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    rnd = np.random.default_rng(3)
    pos = np.load(os.path.join(TRABAJO, "feat_pos.npy")).astype(np.float32)
    neg = np.load(os.path.join(TRABAJO, "feat_neg.npy")).astype(np.float32)
    val_pos = np.load(os.path.join(TRABAJO, "feat_val.npy")).astype(np.float32)
    acav = np.load(os.path.join(DATOS, "openwakeword_features_ACAV100M_2000_hrs_16bit.npy"), mmap_mode="r")
    val = np.load(os.path.join(DATOS, "validation_set_features.npy"))
    log(f"Entrenando en {disp}: {len(pos)} positivos, {len(neg)} parecidos, {acav.shape[0]:,} negativos ACAV100M")
    red = _modelo(torch).to(disp)
    opt = torch.optim.Adam(red.parameters(), lr=1e-4)
    bce = torch.nn.BCELoss(reduction="none")

    def predecir(x):
        red.eval()
        with torch.no_grad():
            r = red(x.to(disp)).cpu().numpy().reshape(-1)
        red.train()
        return r

    mejor, historia = None, []
    for paso in range(1, pasos + 1):
        # calentamiento del ritmo de aprendizaje y peso creciente de los negativos (como la receta oficial)
        lr = 1e-4 + (1e-3 - 1e-4) * min(1, paso / (pasos * 0.2))
        for g in opt.param_groups:
            g["lr"] = lr if paso < pasos * 0.7 else lr * 0.1
        peso_neg = 1 + (60 - 1) * min(1, paso / (pasos * 0.6))
        ini = int(rnd.integers(0, acav.shape[0] - lote * 2))
        xa = np.asarray(acav[ini:ini + lote * 2], np.float32)   # bloque contiguo: lectura rápida del disco
        xp = pos[rnd.integers(0, len(pos), lote)]
        xn = neg[rnd.integers(0, len(neg), lote // 2)]
        x = torch.from_numpy(np.concatenate([xp, xn, xa])).to(disp)
        y = torch.cat([torch.ones(len(xp)), torch.zeros(len(xn) + len(xa))]).to(disp)
        w = torch.cat([torch.ones(len(xp)), torch.full((len(xn) + len(xa),), peso_neg)]).to(disp)
        p = red(x).reshape(-1)
        loss = (bce(p, y) * w).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        if paso % 1000 == 0 or paso == pasos:
            recall = float((predecir(torch.from_numpy(val_pos)) >= 0.5).mean())
            fph, _ = falsos_por_hora(predecir, val, 0.5)
            historia.append({"paso": paso, "recall": round(recall, 3), "falsos_por_hora": round(fph, 2),
                             "perdida": round(loss.item(), 4)})
            log(f"  paso {paso}: reconoce {recall:.0%} de los «Jarvis» de prueba, {fph:.2f} falsas/hora")
            # el mejor: el que más reconoce con menos de 0,5 falsas por hora (si ninguno, el de menos falsas)
            clave = (fph <= 0.5, recall if fph <= 0.5 else -fph)
            if mejor is None or clave > mejor[0]:
                mejor = (clave, {k: v.detach().clone() for k, v in red.state_dict().items()}, historia[-1])
    red.load_state_dict(mejor[1])
    red.eval().cpu()
    # elegir el umbral: el más bajo que deja <= 0,5 falsas por hora
    disp = torch.device("cpu")
    tabla = []
    for u in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        fph, _ = falsos_por_hora(predecir, val, u)
        rec = float((predecir(torch.from_numpy(val_pos)) >= u).mean())
        tabla.append({"umbral": u, "recall": round(rec, 3), "falsos_por_hora": round(fph, 2)})
    sugerido = next((t["umbral"] for t in tabla if t["falsos_por_hora"] <= 0.5), 0.9)
    torch.onnx.export(red, torch.zeros(1, 16, 96), SALIDA, input_names=["x"], output_names=["jarvis_es"],
                      dynamic_axes={"x": {0: "lote"}, "jarvis_es": {0: "lote"}}, opset_version=17, dynamo=False)
    informe = {"modelo": SALIDA, "elegido": mejor[2], "umbrales": tabla, "umbral_sugerido": sugerido,
               "historia": historia, "positivos": len(pos), "parecidos": len(neg),
               "horas_validacion": round(val.shape[0] * 0.08 / 3600, 1), "fecha": time.strftime("%Y-%m-%d %H:%M")}
    json.dump(informe, open(INFORME, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"Modelo guardado en {SALIDA}. Umbral sugerido {sugerido}: " +
        next(f"reconoce {t['recall']:.0%}, {t['falsos_por_hora']} falsas/hora" for t in tabla if t["umbral"] == sugerido))
    return informe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasos", type=int, default=1, help="empezar desde este paso (1-5)")
    ap.add_argument("--entrenamiento", type=int, default=20000)
    a = ap.parse_args()
    try:
        import onnx  # noqa: F401
        import torch  # noqa: F401
    except ImportError as e:
        sys.exit(f"Falta {e.name}. Instálalo con:  .venv\\Scripts\\python.exe -m pip install "
                 + ("torch --index-url https://download.pytorch.org/whl/cu128" if e.name == "torch" else "onnx"))
    os.makedirs(TRABAJO, exist_ok=True)
    sys.path.insert(0, BASE)
    if a.pasos <= 3:
        for f in glob.glob(os.path.join(TRABAJO, "feat_*.npy")):
            os.remove(f)
    if a.pasos <= 1:
        paso_datos()
    if a.pasos <= 2:
        paso_voces()
    if a.pasos <= 4:
        paso_caracteristicas()
    paso_entrenar(a.entrenamiento)


if __name__ == "__main__":
    main()
