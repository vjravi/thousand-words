"""Copy a resumably-fetched HF snapshot (mounted at /src/<repo>) into the volume and add it to the manifest.
python register_local.py <name> <repo> <revision>"""
import json, os, shutil, sys
from common import CACHE
from download import sha256_file

name, repo, rev = sys.argv[1:4]
src, dst = os.path.join("/src", repo), os.path.join(CACHE, "local", name)
if os.path.exists(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)
files = {}
for root, _, fs in os.walk(dst):
    for f in fs:
        if f.endswith((".safetensors", ".pth", ".bin")):
            p = os.path.join(root, f)
            files[os.path.relpath(p, dst)] = {"sha256": sha256_file(p), "bytes": os.path.getsize(p)}
mp = os.path.join(CACHE, "weights_manifest.json")
man = json.load(open(mp)) if os.path.exists(mp) else {}
man[name] = {"source": f"https://huggingface.co/{repo}", "revision": rev, "path": dst, "files": files}
json.dump(man, open(mp, "w"), indent=1, sort_keys=True)
print(json.dumps(man[name], indent=1))
