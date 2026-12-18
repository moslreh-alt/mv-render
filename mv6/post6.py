# pixel post for MV6 frames: 360x640 render -> 180x320 palette (stable Bayer dither) -> 1080x1920 nearest
import sys, os, glob
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
PAL = ["0b0f14","0f1c22","12303a","1b4a55","2a6b73","3f8f92","7fb7b5","c9dedb","eef3ef",
       "1a1418","3a2a22","6b4326","b0662a","f09a3e","ffd27a","5a6770","8f9aa0","6e1418","a8262c"]
pal = []
for h in PAL: pal += [int(h[i:i+2], 16) for i in (0, 2, 4)]
pal += pal[:3] * (256 - len(PAL))
pimg = Image.new("P", (1, 1)); pimg.putpalette(pal)
B = np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]) / 16 - 0.5
def px(im, W=180, H=320, amp=12):
    im = ImageEnhance.Brightness(im.convert("RGB")).enhance(1.2)
    im = ImageEnhance.Contrast(im).enhance(1.08)
    small = im.resize((W, H), Image.BILINEAR)
    a = np.asarray(small).astype(np.float32)
    glow = np.asarray(Image.fromarray(np.clip(a - 170, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4))).astype(np.float32)
    a = np.clip(a + glow * 1.4, 0, 255)
    a = a + np.tile(B, (H // 4 + 1, W // 4 + 1))[:H, :W, None] * amp
    q = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).quantize(palette=pimg, dither=Image.Dither.NONE).convert("RGB")
    return q.resize((1080, 1920), Image.NEAREST)
if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]; os.makedirs(dst, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "[0-9]*.png"))):
        px(Image.open(f)).save(os.path.join(dst, os.path.basename(f)), compress_level=1)
