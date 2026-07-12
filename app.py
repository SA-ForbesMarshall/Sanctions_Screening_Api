from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import requests

# ==============================================================================
# APPLICATION SETUP
# ==============================================================================
app = FastAPI(
    title="EU + OFAC Sanctions Screening Gateway",
    description="Gateway for EU and OFAC sanctions screening using Cloud Run."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==============================================================================
# CONFIGURATION
# ==============================================================================
CLOUD_URL = "https://ofac-test-cloudrun-277374710698.europe-west1.run.app/search"
BEARER_TOKEN = "edc6d1cd-6003-4872-b629-140ffb4811d0"
FIXED_COMPLIANCE_THRESHOLD = 70
TARGET_LISTS = ["EU", "OFAC"] # Query lists individually to prevent upstream service errors

# ==============================================================================
# FRONTEND INTERFACE
# ==============================================================================
@app.get("/", include_in_schema=False)
def serve_dashboard():
    response = FileResponse("templates/index.html")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# ==============================================================================
# SEARCH ROUTING LOGIC
# ==============================================================================
@app.get("/search")
def search_compliance_records(name: str = ""):
    search_term = name.strip().replace("'", "").replace('"', "")

    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    master_matches = []

    # Dynamic loop execution guarantees stability across remote API endpoints
    for list_code in TARGET_LISTS:
        payload = {
            "REFERENCE_ID": "PY-TEST-001",
            "list": list_code,
            "entity_query": search_term,
            "country_query": "",
            "fuzz_threshold": FIXED_COMPLIANCE_THRESHOLD,
            "token": BEARER_TOKEN
        }

        try:
            response = requests.post(CLOUD_URL, json=payload, timeout=10)
            
            if response.status_code == 200:
                raw_data = response.json()
                
                # Resilient extraction check matching cloud engine arrays
                extracted_list = []
                if isinstance(raw_data, list):
                    extracted_list = raw_data
                elif isinstance(raw_data, dict) and "matches" in raw_data:
                    extracted_list = raw_data["matches"]
                    
                for item in extracted_list:
                    # Enforce an explicit tag tracing the active origin source list
                    if "list" not in item and "List" not in item:
                        item["list"] = list_code
                    master_matches.append(item)
                    
        except requests.exceptions.RequestException:
            # Let other target lists continue processing if one temporarily drops
            continue

    # ==============================================================================
    # DEDUPLICATION & NORMALIZATION
    # ==============================================================================
    seen_records = set()
    unique_matches = []

    for match in master_matches:
        entity_name = str(match.get("EntityName", match.get("name", ""))).upper().strip()
        record_id = str(match.get("EntityID", match.get("uid", match.get("ReferenceID", "UNKNOWN"))))
        
        # Deduplicate identical records caught across intersecting lists
        record_fingerprint = (record_id, entity_name)
        if record_fingerprint not in seen_records:
            seen_records.add(record_fingerprint)
            unique_matches.append(match)

    return {
        "query": search_term,
        "count": len(unique_matches),
        "matches": unique_matches
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)