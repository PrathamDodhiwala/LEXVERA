import argparse,getpass,json,sys
from .db import init,connect,create_user,ROOT
from .ingest import official,ingest
from .evaluate import run

def main():
    p=argparse.ArgumentParser(description="LEXVERA local research workspace")
    p.add_argument("command",choices=["setup","serve","ingest-official","download-corpus","evaluate","demo"])
    p.add_argument("--port",type=int,default=8765);p.add_argument("--demo",action="store_true")
    p.add_argument("--reindex",action="store_true",help="Rebuild provisions from the same PDF edition, preserving IDs.")
    args=p.parse_args();init()
    if args.command=="setup":
        with connect() as con: exists=con.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        if exists: print("Account already configured.");return
        name=input("Create username [researcher]: ").strip() or "researcher"
        password=getpass.getpass("Create password (10+ characters): ")
        if password!=getpass.getpass("Confirm password: "):p.error("Passwords do not match.")
        create_user(name,password);print("Account created.")
    elif args.command=="serve":
        with connect() as con: exists=con.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        if not exists:p.error("Run python -m lexvera setup first.")
        import uvicorn
        uvicorn.run("lexvera.app:app",host="127.0.0.1",port=args.port)
    elif args.command in {"ingest-official","download-corpus"}:
        results=official(args.command=="download-corpus",reindex=args.reindex);print(json.dumps(results,indent=2))
        if any("error" in r for r in results):sys.exit(1)
    elif args.command=="demo":
        print(ingest(ROOT/"data/demo.html",{"key":"DEMO","title":"Fictional Research Office Rules — TEST ONLY","kind":"rule","edition":"Synthetic sample, not law","url":""},demo=True))
    elif args.command=="evaluate":
        print(json.dumps(run(args.demo),indent=2))
if __name__=="__main__":main()
