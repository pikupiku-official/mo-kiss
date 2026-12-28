"""Right thumb joint targets in the coordinates of the F501i face, millimetres."""
from copy import deepcopy

IDLE = [(41,-55,-13), (46,-36,6), (35,-10,12.5), (20,6,4.6)]
# The last point is the tip. The pad touches slightly closer to the hand.
BUTTONS = {
    'right': ((10.65,-3.5),'Switch ▶',[(41,-55,-13),(44,-37,7),(30,-13,13),(9,-1.6,1.7)]),
    'left': ((-10.65,-3.5),'Switch ◀',[(40,-54,-13),(29,-34,5),(5,-14,14),(-15,-2,4)]),
    'up': ((0,3.83),'Switch 変 換',[(40,-52,-13),(36,-30,5),(16,-9,14),(-3,6,2.8)]),
    'down': ((0,-10.6),'Switch □',[(41,-55,-13),(36,-40,7),(16,-19,14),(-3,-9,2.5)]),
    'ok': ((0,-3.5),'Enter · i-mode',[(41,-54,-13),(36,-35,6),(16,-14,14),(-3,-2,2.5)]),
}

def place_thumb(pose,name):
    if name=='idle':
        pose[0]=deepcopy(IDLE)
        return None,'Switch ▶'
    key,label,thumb=BUTTONS[name.removesuffix('-lift')]
    if name.endswith('-lift'):
        pose[0]=[tuple(a*.43+b*.57+(3 if i==2 and j>=2 else 0)
                       for i,(a,b) in enumerate(zip(root,tip)))
                 for j,(root,tip) in enumerate(zip(IDLE,thumb))]
        return None,label
    pose[0]=thumb
    return key,label
