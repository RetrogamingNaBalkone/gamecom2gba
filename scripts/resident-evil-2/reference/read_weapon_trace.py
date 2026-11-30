"""Read the private weapon diagnostic ring from an mGBA .ss0 or raw state."""
import argparse
import json
from pathlib import Path
import struct
import zlib

MAGIC=b"RE2WPN1\0"
EVENTS={1:"R before",2:"R after",3:"weapon update",4:"push finished",
        5:"draw pose",6:"resume",7:"grab started",8:"sprite cache full"}


def state_bytes(path):
    data=path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data
    offset=8
    while offset+12<=len(data):
        size=struct.unpack_from(">I",data,offset)[0]
        end=offset+12+size
        if end>len(data):raise ValueError("Truncated PNG chunk")
        kind=data[offset+4:offset+8]
        payload=data[offset+8:offset+8+size]
        crc=struct.unpack_from(">I",data,offset+8+size)[0]
        if zlib.crc32(kind+payload)&0xffffffff!=crc:raise ValueError("PNG checksum mismatch")
        if kind==b"gbAs":return zlib.decompress(payload)
        offset=end
    raise ValueError("No mGBA state chunk")


def records(data):
    offset=data.find(MAGIC)
    if offset<0:raise ValueError("This state has no weapon recorder; use a RE2 weapon-trace build")
    version,words,capacity,cursor,tick=struct.unpack_from("<5I",data,offset+8)
    if (version,words,capacity)!=(1,16,128):raise ValueError("Unsupported weapon trace header")
    if offset+28+capacity*words*4>len(data):raise ValueError("Truncated weapon trace")
    result=[]
    for index in range(max(0,cursor-capacity),cursor):
        row=struct.unpack_from("<16I",data,offset+28+(index%capacity)*64)
        flags,actor=row[4:6]
        result.append({
            "index":index,"tick":row[0],"event":EVENTS.get(row[1],str(row[1])),
            "held":row[2]&0xffff,"pressed":row[2]>>16,
            "equipped":row[3]&255,"weapon":row[3]>>8&255,
            "magazine":row[3]>>16&255,"reserve":row[3]>>24,
            "armed":flags&255,"grabbed":flags>>8&255,
            "pending_grab":flags>>16&255,"struck":flags>>24,
            "kind":actor&255,"depth":actor>>8&255,"facing":actor>>16&255,
            "health":actor>>24,"action":row[6]>>16,"frame":row[6]&0xffff,
            "x":row[7] if row[7]<0x80000000 else row[7]-0x100000000,
            "y":row[8] if row[8]<0x80000000 else row[8]-0x100000000,
            "sequence":hex(row[9]),"pose":hex(row[10]),
            "ready":row[11]&255,"draw":row[11]>>8&255,"fire":row[11]>>16&255,
            "graphic_1":hex(row[12]),"graphic_2":hex(row[13]),
            "area":row[14]&255,"camera":row[14]>>8&255,
            "cartridge_weapon_class":row[14]>>16&255,"timer":row[15]
        })
    return {"tick":tick,"total_records":cursor,"records":result}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("state",type=Path)
    p.add_argument("--out",type=Path,help="explicitly retain the complete decoded JSON")
    args=p.parse_args()
    try:
        report=records(state_bytes(args.state))
    except (OSError,ValueError,struct.error,zlib.error) as error:
        p.exit(2,f"{error}\n")
    if args.out:
        args.out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("tick event          item weapon armed grab action/frame position pointers(sequence/pose)")
    for row in report["records"]:
        print(f'{row["tick"]:4} {row["event"]:14} {row["equipped"]:02X}   {row["weapon"]}      '
              f'{row["armed"]}     {row["grabbed"]}   {row["action"]:02X}/{row["frame"]}        '
              f'{row["x"]},{row["y"]} {row["sequence"]}/{row["pose"]}')


if __name__=="__main__":main()
