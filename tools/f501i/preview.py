"""Exercise the in-game compositing order without changing the pause menu."""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from core.runtime.composite import Composite

OUT=ROOT/'outputs/f501i-study'
BG=ROOT/'outputs/backgrounds-480/BG'
BACKDROPS={'indoor':'classroomBack.jpg.png','outdoor':'test.bg.schoolGate.jpg.png'}

def read(path):
    return cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_UNCHANGED)

def save(filename,frame):
    cv2.imencode('.png',frame)[1].tofile(OUT/filename)

def clock():
    # Temporary dot matrix. The clock is a legibility test, independent of game time.
    a=np.zeros((84,96),np.uint8)
    glyphs={
        '1':['00100','01100','10100','00100','00100','00100','11111'],
        '6':['01110','10000','10000','11110','10001','10001','01110'],
        '2':['01110','10001','00001','00010','00100','01000','11111'],
        '7':['11111','00001','00010','00100','00100','01000','01000'],
    }
    for x,g in zip((10,28,54,72),'1627'):
        pixels=np.array([[int(c) for c in row] for row in glyphs[g]],np.uint8)
        a[33:54,x:x+15]=np.kron(pixels,np.ones((3,3),np.uint8))
    for y in (38,47):
        a[y:y+3,47:50]=1
    for k in range(3):
        a[12-3*k:16,14+4*k:17+4*k]=1
        a[7:14,72+k*5:76+k*5]=1
    for p in [(4,5),(12,5),(8,16)]:
        cv2.line(a,p,(8,10),1,2)
    cv2.rectangle(a,(69,4),(88,16),1,1)
    a[8:13,89:91]=1
    a[4:6,46:49]=1
    a[8:16,46:49]=1
    a[8,44:49]=1
    a[15,44:51]=1
    return a

def demo(name):
    raw=read(OUT/(name+'.png'))
    fg=read(OUT/(name+'-plate.png'))
    assert raw.shape==fg.shape==(480,640,4)
    assert np.array_equal(fg[:,:,3],raw[:,:,3])
    visible=fg[:,:,3]>0
    top=int(np.where(visible)[0].min())
    colors=len(np.unique(fg[visible,:3],axis=0))
    assert colors<=256 and top>0
    assert np.all(visible[-1].nonzero()[0]>245)
    quad=np.array(json.loads((OUT/(name+'.json')).read_text())['lcd'],np.float32)
    lcd=clock()
    H=cv2.getPerspectiveTransform(np.float32([[0,0],[96,0],[96,84],[0,84]]),quad)
    ink=cv2.warpPerspective(lcd,H,(640,480),flags=cv2.INTER_NEAREST).astype(bool)
    assert visible[ink].all()
    # Multiply under the original highlights. The unlettered asset is untouched.
    screen=fg[:,:,:3].copy()
    screen[ink]=(screen[ink]*[.145,.15,.105]+[1,3,3]).astype(np.uint8)
    alpha=fg[:,:,3:4].astype(np.float32)/255
    preview=[]
    for mode,file in BACKDROPS.items():
        bg=read(BG/file)[:,:,:3]
        assert bg.shape==(480,640,3)
        stage=cv2.GaussianBlur(bg,(9,9),1.6)*.79
        rgb=np.rint(alpha*screen+(1-alpha)*stage).astype(np.uint8)
        bgrx=cv2.cvtColor(rgb,cv2.COLOR_BGR2BGRA)
        Composite(4).apply_bgrx(bgrx)
        save(name+'-'+mode+'.png',bgrx[:,:,:3])
        preview.append(bgrx[:,:,:3])
    neutral=np.array([74,70,67])
    def flatten(plate):
        return np.rint(alpha*plate[:,:,:3]+(1-alpha)*neutral).astype(np.uint8)
    save(name+'-proof.png',np.vstack([np.hstack([flatten(raw),flatten(fg)]),np.hstack(preview)]))
    print(name,'top margin',top,'palette',colors,'LCD sides',np.linalg.norm(quad-np.roll(quad,1,axis=0),axis=1).round(1))

if __name__=='__main__':
    for view in sys.argv[1:] or ['hero']:
        demo(view)
