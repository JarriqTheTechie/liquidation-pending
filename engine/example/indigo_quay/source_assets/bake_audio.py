"""Compose and render the quay's original music, outdoor beds and foley into PCM WAVs."""
import wave
from pathlib import Path
import numpy as np

OUT=Path(__file__).resolve().parents[1]/"assets/audio"
RATE=22050
rng=np.random.default_rng(81024)


def save(name, samples):
    stereo=np.column_stack((samples,samples)) if samples.ndim==1 else samples
    with wave.open(str(OUT/(name+".wav")),"wb") as out:
        out.setparams((2,2,RATE,0,"NONE","not compressed"))
        out.writeframes((np.clip(stereo,-1,1)*28500).astype("<i2").tobytes())


def note(pitch, seconds, flute=False):
    t=np.arange(round(seconds*RATE))/RATE
    f=440*2**((pitch-69)/12)
    phase=2*np.pi*f*t+.033*np.sin(t*31)
    if flute:
        return ((np.sin(phase)+.16*np.sin(2*phase)+.075*np.sin(3*phase))*
                np.minimum(1,t*6)*np.minimum(1,(seconds-t)*5)*(.86+.14*np.sin(21*t)))
    return sum(np.sin(phase*h)*np.exp(-t*(2+h*.74))/h**1.25 for h in (1,2,3,5,7))*np.minimum(1,t*250)


def score(battle):
    beat=.36 if battle else .52
    count=64
    out=np.zeros((round(beat*count*RATE),2))
    def place(start, sound, volume, pan):
        pos=(np.arange(len(sound))+round(start*beat*RATE))%len(out)
        for j,level in enumerate((1-pan,pan)):
            np.add.at(out[:,j],pos,sound*volume*level)
    roots=(50,53,48,45) if battle else (50,55,48,53)
    for bar in range(8):
        base=roots[bar%4]
        for k,interval in enumerate((0,7,12,7,3,10,7,12)):
            place(bar*8+k,note(base+interval,1.25),.19 if k%2==0 else .12,.35)
        for k in (0,4):
            place(bar*8+k,note(base-12,1.8),.31,.5)
        if battle:
            for k in (0,3,4,6.5):
                t=np.arange(round(.31*RATE))/RATE
                drum=np.sin(2*np.pi*(56*t+1.8*(1-np.exp(-t*12))))*np.exp(-t*14)
                place(bar*8+k,drum,.48,.56)
        lead=(12,15,19,17) if bar%2==0 else (19,17,15,12)
        for k,n in enumerate(lead):
            place(bar*8+(0,2.5,4,6)[k],note(base+n,beat*(1.6 if k!=2 else 1.3),True),.19,.64)
    save("steel" if battle else "ferry",out)


def beds():
    n=RATE*13
    t=np.arange(n)/RATE
    def noise(width):
        v=np.convolve(rng.normal(size=n+width-1),np.ones(width)/np.sqrt(width),"valid")
        return v
    waves=(.11*noise(11)+.065*noise(180))*(.56+.25*np.cos(2*np.pi*t/6.5)+.17*np.sin(2*np.pi*t/2.6))
    save("water",np.column_stack((waves,np.roll(waves,710))))
    murmur=np.zeros((n,2))
    for i in range(29):
        start=rng.integers(0,n)
        dur=rng.uniform(.58,1.83)
        u=np.arange(round(RATE*dur))/RATE
        pitch=rng.uniform(103,210)
        phase=2*np.pi*(pitch*u+2.3*np.sin(u*3+i))
        syllables=np.maximum(0,.54+.46*np.cos(u*rng.uniform(15,25)))**1.5*np.sin(np.pi*u/dur)
        voice=sum(np.sin(h*phase)*(.9*np.exp(-((h*pitch-550)/290)**2)+.20*np.exp(-((h*pitch-1450)/330)**2))/h**.55 for h in range(1,17))*syllables
        pan=rng.uniform(.14,.86)
        for j,gain in enumerate((pan,1-pan)):
            np.add.at(murmur[:,j],(start+np.arange(len(u)))%n,voice*.13*gain)
    save("market",murmur)


def foley():
    for name,dur in (("step",.22),("timber",.22),("swing",.31),("impact",.24),("ring",.60),("splinter",.75)):
        t=np.arange(round(dur*RATE))/RATE
        noise=rng.normal(0,1,len(t))
        if name=="ring":
            s=sum(np.sin(2*np.pi*f*t)*np.exp(-t*d)*a for f,d,a in ((840,10,.4),(1860,8,.28),(3310,13,.16),(2712,9,.13)))
        elif name=="swing":
            s=np.convolve(noise,np.ones(14)/14,"same")*np.sin(np.pi*t/dur)**2
        elif name=="splinter":
            s=np.zeros_like(t)
            for when in (0,.045,.10,.19,.32,.47):
                u=np.maximum(0,t-when)
                s+=np.where(t>=when,(noise*.26+np.sin(2*np.pi*154*u)*.42)*np.exp(-u*29),0)
        else:
            freq={"step":82,"timber":147,"impact":64}[name]
            s=(np.sin(t*2*np.pi*freq)*.61+np.convolve(noise,np.ones(4)/4,"same")*.6)*np.exp(-t*(28 if name=="step" else 22))
        save(name,s*np.minimum(1,t*650))


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    score(False)
    score(True)
    beds()
    foley()

