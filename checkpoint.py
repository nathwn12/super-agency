"""Local, portable recovery bundles for explicitly selected project files.
No command execution, automatic rollback, or credentials. Index integrity
requires keeping the printed receipt separately. A digest is not approval.
"""
import argparse,hashlib,json,os,re,sys
from pathlib import Path
def digest(data):return hashlib.sha256(data).hexdigest()
def check(condition,reason):
    if not condition:raise ValueError(reason)
def _is_reserved(name):
    check_reserved=getattr(os.path,"isreserved",None)
    if check_reserved is not None:return check_reserved(name)
    checker=getattr(Path(name),"is_reserved",None)
    return checker() if checker is not None else False
def source(root,name):
    parts=name.split("/")
    check(all(re.fullmatch(r"[\w.-]+",x) and not x.endswith(".") and
              not re.search(r"(?i)^(\.git|\.env|credentials?|secrets?|auth\.json|id_rsa|.*\.(pem|pfx|key))($|\.)",x)
              and not _is_reserved(x) for x in parts),"unsafe or sensitive path")
    path=root
    for part in parts:
        path=path/part
        check(not path.is_symlink() and not path.is_junction(),"linked path")
    return path
def snapshot(root,folder,files,goal,next_check):
    check(0<len(files)<=200 and len({s.casefold() for s in files})==len(files),"duplicate or excessive scope")
    check(goal.strip() and next_check.strip(),"goal and next check required")
    rows={}
    total=0
    for name in files:
        p=source(root,name)
        check(p.is_file() and p.stat().st_size<=4000000,"missing or oversized input")
        data=p.read_bytes()
        total+=len(data)
        check(total<=16000000,"bundle too large")
        rows[name]=data
    folder.mkdir(mode=0o700)
    index=dict(version=1,goal=goal,next_check=next_check,files={n:digest(d) for n,d in rows.items()})
    for n,data in rows.items():
        dest=folder/index["files"][n]
        if not dest.exists():dest.write_bytes(data)
    body=json.dumps(index,sort_keys=True,ensure_ascii=False).encode()
    with (folder/"index.json").open("xb") as fh:
        fh.write(body)
        fh.flush()
        os.fsync(fh.fileno())
    return digest(body)
def inspect(root,folder,receipt,dest=None):
    raw=source(folder,"index.json").read_bytes()
    check(digest(raw)==receipt,"index changed")
    info=json.loads(raw)
    check(info["version"]==1,"wrong version")
    changed=[]
    contents={}
    for name,key in info["files"].items():
        check(re.fullmatch("[a-f0-9]{64}",key),"bad digest")
        data=source(folder,key).read_bytes()
        check(digest(data)==key,"damaged snapshot")
        current=source(root,name)
        if not current.is_file() or digest(current.read_bytes())!=key:changed.append(name)
        contents[name]=data
    if dest is not None:
        dest.mkdir(mode=0o700)
        for name,data in contents.items():
            p=source(dest,name)
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open("xb") as fh:fh.write(data)
    return dict(goal=info["goal"],next_check=info["next_check"],changed=changed,files=len(contents))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for action in ("save","check","extract"):
        p=sub.add_parser(action)
        p.add_argument("bundle",type=Path)
        if action=="save":
            p.add_argument("--goal",required=True)
            p.add_argument("--next",required=True)
            p.add_argument("files",nargs="+",help="relative paths with forward slashes")
        else:
            p.add_argument("receipt")
            if action=="extract":p.add_argument("destination",type=Path)
    a=parser.parse_args()
    if a.action=="save":
        print(snapshot(Path.cwd(),a.bundle,a.files,a.goal,a.next))
        return 0
    result=inspect(Path.cwd(),a.bundle,a.receipt,getattr(a,"destination",None))
    print(json.dumps(result))
    return int(a.action=="check" and bool(result["changed"]))
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError,KeyError) as e:sys.exit("checkpoint rejected: "+str(e))
