"""Offline, deterministic illustrations. These are samples, not event photos."""
from io import BytesIO
from PIL import Image, ImageDraw


def illustration(theme, variant=0):
    w, h = 1200, 760
    palettes = [('124656','377c7a','e8c57d'), ('164b45','659583','e4c58d'), ('243e60','6582a1','efd69c')]
    dark, mid, gold = ['#'+v for v in palettes[variant % len(palettes)]]
    image = Image.new('RGB', (w,h), dark)
    draw = ImageDraw.Draw(image)
    for y in range(h):
        a = y / h
        rgb = tuple(int(int(dark[i:i+2],16)*(1-a*.5)+int(mid[i:i+2],16)*a*.5) for i in (1,3,5))
        draw.line((0,y,w,y), fill=rgb)
    for x in range(-200,1400,160):
        draw.line((x,0,x+760,760), fill=mid, width=1)
    draw.ellipse((870,70,1010,210), fill=gold)
    if theme in ['camp','sky']:
        draw.polygon([(0,650),(270,200),(520,520),(780,130),(1200,650)], fill=mid)
        draw.polygon([(0,760),(0,650),(450,350),(800,760)], fill='#173f45')
        draw.polygon([(700,760),(950,420),(1200,650),(1200,760)], fill='#315a62')
        draw.polygon([(390,685),(530,420),(690,685)], fill=gold, outline='#fcf0cd', width=5)
        draw.line((530,420,530,685),fill=dark,width=6)
        for x,y in [(100,100),(380,90),(660,55),(1070,300),(510,200)]:
            draw.line((x-8,y,x+8,y),fill='#fff5d7',width=3); draw.line((x,y-8,x,y+8),fill='#fff5d7',width=3)
    elif theme in ['quran','books']:
        draw.rounded_rectangle((280,180,920,580),radius=30,fill='#f2e9d4',outline=gold,width=10)
        draw.polygon([(600,220),(350,170),(350,540),(600,600)],fill='#fff7e4')
        draw.polygon([(600,220),(850,170),(850,540),(600,600)],fill='#e7d8b9')
        draw.line((600,220,600,600),fill=gold,width=8)
        for y in range(250,490,40):
            draw.line((390,y,550,y+20),fill='#8b947f',width=5)
            draw.line((650,y+20,810,y),fill='#8b947f',width=5)
        draw.line((430,665,770,555),fill=gold,width=18)
        draw.line((430,555,770,665),fill=gold,width=18)
    elif theme == 'youth':
        for x,y in [(360,320),(600,250),(840,320)]:
            draw.ellipse((x-55,y-120,x+55,y-10),fill=gold)
            draw.rounded_rectangle((x-80,y,x+80,y+210),radius=60,fill=mid,outline='#e8d6b0',width=4)
        draw.rounded_rectangle((220,520,980,630),radius=20,fill='#d7bd87')
        draw.polygon([(460,500),(600,530),(740,500),(600,580)],fill='#fff6de')
    else:
        draw.rectangle((220,390,980,640), fill=mid, outline=gold, width=6)
        draw.pieslice((390,140,810,550),180,360,fill=gold)
        draw.rectangle((390,345,810,410),fill=gold)
        for x in [260,900]:
            draw.rectangle((x-25,200,x+25,500),fill='#e4d7ba')
            draw.polygon([(x-45,205),(x,110),(x+45,205)],fill=gold)
        for x in [360,600,840]:
            draw.rounded_rectangle((x-60,450,x+60,640),radius=55,fill=dark,outline=gold,width=4)
        draw.line((600,100,600,160),fill=gold,width=5)
        draw.ellipse((582,74,618,110),outline=gold,width=4)
    draw.rounded_rectangle((30,30,w-30,h-30),radius=28,outline=gold,width=2)
    output=BytesIO(); image.save(output,'WEBP',quality=88)
    return output.getvalue()
