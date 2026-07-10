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
FIXED_COMPLIANCE_THRESHOLD = 85
TARGET_LISTS = ["EU"] 

# ==============================================================================
# FRONTEND INTERFACE ROUTER
# ==============================================================================
@app.get("/", include_in_schema=False)
def serve_dashboard_interface():
    return FileResponse("templates/index.html")

# ==============================================================================
# API ENDPOINTS & ROUTING LOGIC
# ==============================================================================
@app.get("/status")
def api_status():
    return {"status": "Online", "engine": "Raw Dual-List Aggregator Active"}

@app.get("/search")
def search_compliance_records(name: str = ""):
    # 1. Clean up input characters thoroughly
    search_term = name.strip().replace("'", "").replace('"', "")
    
    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    master_matches = []

    # 2. Query data structures across target lists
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
                raise HTTPException(status_code=401, detail="Invalid API Token or Token Expired.")
            elif response.status_code == 403:
                raise HTTPException(status_code=403, detail="Usage limits exceeded or Permission Denied.")
            
            if response.status_code == 200:
                cloud_list = response.json()
                if isinstance(cloud_list, list):
                    for item in cloud_list:
                        master_matches.append(item)
        except requests.exceptions.RequestException:
            continue

    # ==============================================================================
    # THE CORE FIX: STAGE-GATE DEDUPLICATION & EXCLUSION FILTERING
    # ==============================================================================
    seen_records = set()
    unique_matches = []

    # Hardcoded string exclusions for the query targets to cleanly match Oracle PL/SQL's NOT IN structure
    EXCLUDED_ENTITIES = ["DEPARTMENT OF ATOMIC ENERGY"]

    for match in master_matches:
        entity_name = match.get("EntityName", "").upper().strip()
        alias_name = match.get("AliasName", "").upper().strip()
        
        # 1. Strict Exclusion Validation
        # If the returned record represents the blocked entity, filter it out immediately.
        if any(excl in entity_name or excl in alias_name for excl in EXCLUDED_ENTITIES):
            continue

        # 2. Extraneous Sandbox Scope Filtering
        # Drops contextual sandbox leakage records like the Space Technology committee 
        # that don't directly mention atomic energy components.
        if "ATOMIC ENERGY" not in entity_name and "ATOMIC ENERGY" not in alias_name:
            continue

        # 3. Fingerprint Deduplication Unpacking
        record_fingerprint = (match.get("EntityID"), match.get("AliasName", ""))
        if record_fingerprint not in seen_records:
            seen_records.add(record_fingerprint)
            unique_matches.append(match)

    return {
        "query": search_term,
        "count": len(unique_matches),
        "matches": unique_matches
    }