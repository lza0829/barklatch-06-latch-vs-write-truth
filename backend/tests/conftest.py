import os
import tempfile

# 必须在任何 app 模块导入前落位：config 在导入期定库路径
_TMP = tempfile.mkdtemp(prefix="barklatch-test-")
os.environ["BARKLATCH_DB"] = os.path.join(_TMP, "test.db")
