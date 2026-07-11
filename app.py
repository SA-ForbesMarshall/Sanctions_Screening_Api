# ==============================================================================
# IMPORT REQUIRED LIBRARIES
# ==============================================================================
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import requests

# ==============================================================================
# APPLICATION SETUP & CONFIGURATION
# ==============================================================================
app = FastAPI(
    title="Unified EU & US Sanctions Gateway",
    description="Automated dual-list compliance router returning raw data structures."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==============================================================================
# GLOBAL CONSTANTS & EXTERNAL ENDPOINT SECURE SCHEMAS
# ==============================================================================
CLOUD_URL = "https://ofac-test-cloudrun-277374710698.europe-west1.run.app/search"
BEARER_TOKEN = "edc6d1cd-6003-4872-b629-140ffb4811d0"
# Lowered to 70 to pick up partial text strings (like Nayara and other entities)
FIXED_COMPLIANCE_THRESHOLD = 85
TARGET_LISTS = ["EU", "OFAC"] 

# ==============================================================================
# FRONTEND INTERFACE ROUTER (WITH ANTI-CACHE LOGIC)
# ==============================================================================
@app.get("/", include_in_schema=False)
def serve_dashboard_interface():
    """Serves the dashboard UI while actively forcing browsers not to cache it."""
    response = FileResponse("templates/index.html")
    # Tell the browser to revalidate and never store this layout in local memory
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# ==============================================================================
# API ENDPOINTS & ROUTING LOGIC
# ==============================================================================
@app.get("/status")
def api_status():
    return {"status": "Online", "engine": "Raw Dual-List Aggregator Active"}

@app.get("/search")
def search_compliance_records(name: str = ""):
    search_term = name.strip().replace("'", "").replace('"', "")
    
    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    master_matches = []

    for list_code in TARGET_LISTS:
        payload = {
            "REFERENCE_ID": "PY-TEST-001",
            "list": list_code,
            "entity_query": search_term,
            "country_query": " ",
            "fuzz_threshold": FIXED_COMPLIANCE_THRESHOLD,
            "token": BEARER_TOKEN            
        }

        try:
            response = requests.post(CLOUD_URL, json=payload, timeout=10)
            
            if response.status_code == 401:
                raise HTTPException(status_code=401, detail=f"Invalid Token on [{list_code}].")
            elif response.status_code == 403:
                raise HTTPException(status_code=403, detail=f"Quota Limit Exceeded on [{list_code}].")
            
            if response.status_code == 200:
                cloud_list = response.json()
                if isinstance(cloud_list, list):
                    for item in cloud_list:
                        master_matches.append(item)
        except requests.exceptions.RequestException:
            continue

    # ==============================================================================
    # DEDUPLICATION & PURE TRANSPARENT STREAMING
    # ==============================================================================
    seen_records = set()
    unique_matches = []

    for match in master_matches:
        entity_name = str(match.get("EntityName", match.get("name", ""))).upper().strip()
        alias_name = str(match.get("AliasName", match.get("alias", ""))).upper().strip()
        record_id = str(match.get("EntityID", match.get("uid", match.get("ReferenceID", ""))))
        
        # Deduplicate using (id, name) to ensure unique UI outputs
        record_fingerprint = (record_id, entity_name)
        if record_fingerprint not in seen_records:
            seen_records.add(record_fingerprint)
            
            unique_matches.append({
                "source": match.get("list", match.get("List", "UNKNOWN")),
                "entity_type": match.get("Type", match.get("entity_type", "enterprise")),
                "name": match.get("EntityName", match.get("name", entity_name)),
                "alias": match.get("AliasName", match.get("alias", alias_name)),
                "address": match.get("Address", "N/A"),
                "country": match.get("Country", match.get("country", "GLOBAL")),
                "program": match.get("Program", "Sanctions Alert"),
                "match_score": match.get("Score", match.get("match_score", 100))
            })

    return {
        "query": search_term,
        "count": len(unique_matches),
        "matches": unique_matches
    }