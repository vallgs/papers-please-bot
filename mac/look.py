"""Planche des dernières images du run en cours : look.py [pas] -> mac/captures/tas_test/look.png"""
import sys,glob
from PIL import Image
k=int(sys.argv[1]) if len(sys.argv)>1 else 3
d=sorted(glob.glob('mac/captures/run_*/'),key=lambda p:__import__('os').path.getmtime(p))[-1]
f=sorted(glob.glob(d+'*.png'))[:-1][-6*k:][::k]
s=Image.new('RGB',(1140,1050))
for i,p in enumerate(f): s.paste(Image.open(p).convert('RGB').resize((570,348)),((i%2)*570,(i//2)*350))
s.save('mac/captures/tas_test/look.png'); print(d,f[0][-8:],f[-1][-8:])
