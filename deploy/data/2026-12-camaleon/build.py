"""Embed data.json and Camaleon's logo + square icon into prod_data.py -> prod_data.built.py.

python deploy/data/2026-12-camaleon/build.py   (from the repo root)
"""
import base64
import pathlib

here = pathlib.Path(__file__).parent
client = here.parents[2] / "storefront-frontend/src/clients/client-1--Cameleonpayyans"
s = (here / "prod_data.py").read_text()
for key, f in (("__DATA__", here / "data.json"), ("__LOGO__", client / "logo.png"), ("__ICON__", client / "logo-square.png")):
    s = s.replace(key, base64.b64encode(f.read_bytes()).decode())
(here / "prod_data.built.py").write_text(s)
print(len(s), "bytes ->", here / "prod_data.built.py")
