"""Ordinary-input shotgun pickup, combat and reload for the campaign pilot."""
from collections import deque

A,B,SELECT,UP,DOWN,LEFT,RIGHT,R=8,0,2,4,5,6,7,11


def grid(slot):
    return (RIGHT,)*(slot%2)+(DOWN,)*(slot//2)


class ShotgunExercise:
    def __init__(self):
        self.menu=deque()
        self.phase=0
        self.armed=False
        self.shots=0
        self.last_mag=None
        self.damage=False
        self.last_enemy=None

    def queue(self,keys):
        for key in keys:
            self.menu.extend([()]*12+[(key,)]*4)

    def equip(self,slot):
        self.queue((SELECT,)+grid(slot)+(A,)*(4 if slot else 3)+(SELECT,))

    def opening(self,s,frame,walk,interact):
        """Called in the ordinary first-checkpoint controller after interruptions."""
        if self.menu:return self.menu.popleft()
        room=tuple(s[0x208:0x20a]);bag=s[0x262:0x268]
        if room==(0,4) and s[0x290]&1:
            if s[0x233]&15:return walk(4)
            if s[0x234]<150:return walk(2)
            if s[0x234]>175:return walk(6)
            if s[0x233]>>4!=2:return walk(2)
            return interact()
        if 2 not in bag:return None
        if s[0x268]!=2 and self.phase==0:
            self.equip(bag.index(2));self.phase=1
            return ()
        if self.phase==1:
            if s[0x268]!=2:return ()
            self.phase=2
        if self.phase==2:
            foes=[s[0x217+9*i:0x220+9*i] for i in range(3)]
            if self.last_mag is not None and s[0x295]<self.last_mag:self.shots+=self.last_mag-s[0x295]
            self.last_mag=s[0x295]
            if self.last_enemy is not None:
                index,hp=self.last_enemy
                if foes[index][6]<hp:self.damage=True
            if self.shots>=2 and self.damage:
                self.phase=3
                return (R,) if self.armed else ()
            targets=[e for e in foes if e[0] in (1,3) and e[6] and (e[1]&15)==(s[0x233]&15)]
            if not targets:return ((A,) if frame%80<12 else ()) if self.armed else None
            e=min(targets,key=lambda e:abs(e[2]-s[0x234]))
            target=2 if e[2]>s[0x234] else 6
            self.last_enemy=foes.index(e),e[6]
            if s[0x233]>>4!=target:return walk(target)
            if not self.armed:
                self.armed=True
                return (R,)
            return (A,) if frame%80<12 else ()
        if self.phase==3:
            self.equip(0);self.phase=4
            return ()
        return None


class ShotgunReload:
    """After the opening combat, collect shells and empty a magazine normally.
    Store ribbons to make room, then store the shotgun and shells after use.
    The route continues with the same handgun and puzzle-item controls.
    """
    def __init__(self):
        self.menu=deque();self.phase=0;self.armed=False
        self.previous=None;self.shots=0;self.reloaded=False

    def queue(self,keys):
        for key in keys:self.menu.extend([()]*12+[(key,)]*4)

    def update(self,pilot):
        s=pilot.state;bag=s[0x262:0x268]
        if self.menu:return self.menu.popleft()
        storage=bool(s[0x270]&128)
        if self.phase==0 and storage:
            self.queue(grid(bag.index(11))+(A,)+(DOWN,)*3+(A,SELECT))
            self.phase=1;return ()
        if self.phase==1:
            if s[0x290]&8:return pilot.approach_item(6,25,44)
            assert 16 in bag,'Shotgun shells were not collected'
            slot=bag.index(2)
            self.queue((SELECT,)+grid(slot)+(A,)*(4 if slot else 3)+(SELECT,))
            self.phase=2;return ()
        if self.phase==2:
            assert s[0x268]==2,'Shotgun equip failed'
            if self.previous is not None:
                mag,reserve=self.previous
                if s[0x295]<mag:self.shots+=mag-s[0x295]
                if s[0x297]<reserve and s[0x295]>mag:self.reloaded=True
            self.previous=s[0x295],s[0x297]
            if self.reloaded and self.shots>=6:
                self.phase=3
                print('Shotgun magazine emptied and reloaded through ordinary fire controls',flush=True)
                return (R,)
            if pilot.facing!=2:return pilot.turn(2)
            if not self.armed:self.armed=True;return (R,)
            return (A,) if pilot.frame%80<12 else ()
        if self.phase==3 and storage:
            self.queue(grid(bag.index(2))+(A,)+(DOWN,)*4+(A,SELECT))
            self.phase=4;return ()
        if self.phase==4 and storage:
            self.queue(grid(bag.index(16))+(A,)+(DOWN,)*5+(A,SELECT))
            self.phase=5;return ()
        return None
