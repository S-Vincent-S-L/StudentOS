"""Build-independent release checks for the unbundled client and Python API."""
import ast
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.main import app
for file in sorted(ROOT.rglob("*.py")):
    if not any(part.startswith(".") for part in file.relative_to(ROOT).parts):
        ast.parse(file.read_text(),filename=str(file))
for file in sorted((ROOT/"web").glob("*.js")):
    subprocess.run(["node","--check",str(file)],check=True)
schema=app.openapi()
assert "/api/auth/register" in schema["paths"]
assert "/api/tasks" in schema["paths"]
assert "/api/integrations/{p}/callback" in schema["paths"]
assert "app.js" in (ROOT/"web/index.html").read_text()
print("Python and JavaScript syntax passed. OpenAPI generated for",len(schema["paths"]),"paths.")
