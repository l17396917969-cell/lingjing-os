import os
from dotenv import load_dotenv

load_dotenv()

INVENTREE_URL = os.getenv("INVENTREE_URL", "http://localhost:8000")
INVENTREE_TOKEN = os.getenv("INVENTREE_TOKEN", "")
INVENTREE_USER = os.getenv("INVENTREE_USER", "")
INVENTREE_PASS = os.getenv("INVENTREE_PASS", "")

DOLIBARR_URL = os.getenv("DOLIBARR_URL", "http://localhost:8081")
DOLIBARR_API_KEY = os.getenv("DOLIBARR_API_KEY", "")

MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8080"))


# APS/TMS MCP Server (via SSH tunnel)
APS_TMS_MCP_URL = os.getenv("APS_TMS_MCP_URL", "http://localhost:8090")
