"""Export public HTML only, without importing or starting the backend."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'app'))
from confia_lean_auditor.mobile_documents import compose
static = ROOT / 'app/confia_lean_auditor/static'
print(json.dumps({
    'mobile/workspace.html': compose(static / 'tme/index.html'),
    'mobile/institutional.html': compose(static / 'index.html', institutional=True),
}))
