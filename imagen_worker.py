"""
Proceso aparte que genera UNA imagen con diffusers y termina (así libera toda la memoria de video).
Lo llama imagenes.py:  python imagen_worker.py '<json con los parámetros>'
"""
import json
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")


def main():
    p = json.loads(sys.argv[1])
    import torch
    from diffusers import AutoPipelineForText2Image

    cuda = torch.cuda.is_available()
    dtype = torch.float16 if cuda else torch.float32
    kwargs = {"torch_dtype": dtype}
    if cuda:
        kwargs["variant"] = "fp16"
    t0 = time.time()
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(p["modelo"], **kwargs)
    except Exception:
        kwargs.pop("variant", None)                 # algunos modelos no publican la variante fp16
        pipe = AutoPipelineForText2Image.from_pretrained(p["modelo"], **kwargs)
    if cuda:
        libre = torch.cuda.mem_get_info()[0] / 2**30
        if libre < 7 and "xl" in p["modelo"].lower():
            pipe.enable_model_cpu_offload()         # SDXL en tarjetas de 8 GB
        else:
            pipe = pipe.to("cuda")
    gen = torch.Generator("cuda" if cuda else "cpu").manual_seed(int(p.get("semilla") or int(time.time()) % 2**31))
    img = pipe(prompt=p["prompt"], negative_prompt=p.get("negativo") or None,
               num_inference_steps=int(p.get("pasos", 4)), guidance_scale=float(p.get("guia", 0.0)),
               width=int(p.get("ancho", 512)), height=int(p.get("alto", 512)), generator=gen).images[0]
    os.makedirs(os.path.dirname(p["salida"]), exist_ok=True)
    img.save(p["salida"])
    print(json.dumps({"ok": True, "ruta": p["salida"], "segundos": round(time.time() - t0, 1),
                      "dispositivo": "GPU" if cuda else "CPU"}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"}))
