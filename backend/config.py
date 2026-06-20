import os
from dotenv import load_dotenv

load_dotenv()

INVENTREE_URL = os.getenv("INVENTREE_URL", "http://localhost:8000")
INVENTREE_TOKEN = os.getenv("INVENTREE_TOKEN", "")
INVENTREE_USER = os.getenv("INVENTREE_USER", "")
INVENTREE_PASS = os.getenv("INVENTREE_PASS", "")

DOLIBARR_URL = os.getenv("DOLIBARR_URL", "http://localhost:8081")
DOLIBARR_API_KEY = os.getenv("DOLIBARR_API_KEY", "")

# 数据源开关：mock=确定性单一真值源（现场无外网默认）；inventree=接真系统
# 由 .env 显式决定，不由网络可达性隐式回退。将来可拆 DATA_SOURCE_WMS/MES 分源接入。
DATA_SOURCE = os.getenv("DATA_SOURCE", "mock")

MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8080"))
MCP_API_TOKEN = os.getenv("MCP_API_TOKEN", "")
