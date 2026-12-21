import sys
from PIL import Image, ImageDraw, ImageFont
src, out = sys.argv[1], sys.argv[2]
B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
N = 1024
pic = Image.open(src).convert("RGB").crop((28, 48, 468, 339)); pic = pic.resize((N, round(pic.height * N / pic.width)), Image.LANCZOS)
lines = ["Perfectly balanced,", "as all loot tables should be."]
f = ImageFont.truetype(B, 72); lead = 90
top = 0
im = Image.new("RGB", (N, N), "black"); im.paste(pic, (0, top))
d = ImageDraw.Draw(im)
for i, l in enumerate(lines):
    d.text((N // 2, pic.height + (N - pic.height - lead * len(lines)) // 2 + lead * i + lead // 2), l, font=f, fill="white", anchor="mm")
im.save(out + "-1024.png"); im.resize((512, 512), Image.LANCZOS).save(out + "-512.png"); im.resize((256, 256), Image.LANCZOS).save(out + ".webp", quality=92)
