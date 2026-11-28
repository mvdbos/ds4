import struct
SZ={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
def index(path):
    f=open(path,'rb'); buf=f.read(64<<20); pos=8
    nt,nkv=struct.unpack_from("<QQ",buf,pos); pos+=16
    def rs(p):
        n,=struct.unpack_from("<Q",buf,p); return bytes(buf[p+8:p+8+n]).decode('utf8','replace'), p+8+n
    align=32
    for _ in range(nkv):
        k,pos=rs(pos); t,=struct.unpack_from("<I",buf,pos); pos+=4
        if t==8: _,pos=rs(pos)
        elif t==9:
            et,=struct.unpack_from("<I",buf,pos); n,=struct.unpack_from("<Q",buf,pos+4); pos+=12
            if et==8:
                for _ in range(n): _,pos=rs(pos)
            else: pos+=SZ[et]*n
        else:
            if k=="general.alignment": align=struct.unpack_from("<I",buf,pos)[0]
            pos+=SZ[t]
    infos={}
    for _ in range(nt):
        name,pos=rs(pos); nd,=struct.unpack_from("<I",buf,pos); pos+=4
        dims=struct.unpack_from("<"+"Q"*nd,buf,pos); pos+=8*nd
        tt,off=struct.unpack_from("<IQ",buf,pos); pos+=12
        infos[name]=(dims,tt,off)
    ds=(pos+align-1)//align*align
    return infos,ds
