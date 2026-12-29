"""Fetch pinned, non-executable OPUS-MT model data. Run before the step with secrets."""
import hashlib
from pathlib import Path
import tempfile
import urllib.request

URL="https://huggingface.co/Sams200/opus-mt-en-fr/resolve/23ae42078709c9a6a98b06405872d09a96f721c7/"
ROOT=Path(__file__).resolve().parents[1]/".translation"
FILES={
    "model.bin": "920c2e224a422cc40a7319007dbeabce82ca3b5bd7b6027a6d7882b671feb094",
    "config.json": "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af",
    "shared_vocabulary.json": "a157eb51a42817dd1ae4bc46cecf66e591ab32641df936da292bd09f2728631b",
    "source.spm": "173e9f493a668fe396d599e28d414a201193094e6ffd7a4678e5aab0f6d3d838",
    "target.spm": "78d0e717c77053f1c4b856d8661d9cb87c64f083a35418c087b9146300e4f585",
}


def matches(path,expected):
    if not path.is_file() or path.is_symlink():return False
    sha=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):sha.update(chunk)
    return sha.hexdigest()==expected


def fetch():
    ROOT.mkdir(exist_ok=True)
    for name,digest in FILES.items():
        dest=ROOT/name
        if matches(dest,digest):continue
        with tempfile.TemporaryDirectory(dir=ROOT) as d:
            tmp=Path(d)/name
            with urllib.request.urlopen(URL+name,timeout=45) as incoming,tmp.open("xb") as file:
                for chunk in iter(lambda:incoming.read(1024*1024),b""):
                    if file.tell()+len(chunk)>301000000:raise ValueError()
                    file.write(chunk)
            if not matches(tmp,digest):raise ValueError("Invalid model file.")
            tmp.replace(dest)
        print(name,"OK",flush=True)


if __name__=="__main__":
    fetch()
