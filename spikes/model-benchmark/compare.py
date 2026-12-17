"""Compare two render folders: byte equality, # differing 8-bit channel values, max |diff|, latent max |diff|.
python compare.py /out/renders/A /out/renders/B"""
import hashlib, os, sys
import numpy as np
from PIL import Image


def main(a, b):
    names = sorted(set(os.listdir(a)) & set(os.listdir(b)))
    for n in names:
        pa, pb = os.path.join(a, n), os.path.join(b, n)
        if n.endswith(".png"):
            ba, bb = open(pa, "rb").read(), open(pb, "rb").read()
            ia = np.asarray(Image.open(pa).convert("RGB"), dtype=np.int16)
            ib = np.asarray(Image.open(pb).convert("RGB"), dtype=np.int16)
            d = np.abs(ia - ib)
            print(f"{n}: bytes_equal={ba == bb} diff_values={int((d > 0).sum())}/{d.size} "
                  f"max_abs={int(d.max())} mean_abs={d.mean():.4f}")
        elif n.endswith(".npy"):
            la, lb = np.load(pa), np.load(pb)
            print(f"{n}: latent_equal={np.array_equal(la, lb)} max_abs={np.abs(la - lb).max():.3e} "
                  f"n_diff={int((la != lb).sum())}/{la.size}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
