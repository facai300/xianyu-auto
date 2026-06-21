import sys, os, argparse, uvicorn

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", type=str, default="localhost")
    parser.add_argument("--port", type=int, default=7979)
    args = parser.parse_args()
    uvicorn.run("src.main:app", host=args.host, port=args.port, reload=False, log_config=None)
