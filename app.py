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
FIXED_COMPLIANCE_THRESHOLD = 70  # Lowered to 70 to pick up partial text strings

# ==============================================================================
# FRONTEND
# ==============================================================================
@app.get("/", include_in_schema=False)
def serve_dashboard():
    response = FileResponse("templates/index.html")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# ==============================================================================
# STATUS
# ==============================================================================
@app.get("/status")
def status():
    return {
        "status": "Online",
        "engine": "EU + OFAC Sanctions Screening Gateway"
    }

# ==============================================================================
# SEARCH
# ==============================================================================
@app.get("/search")
def search_compliance_records(name: str = ""):
    search_term = name.strip().replace("'", "").replace('"', "")

    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    payload = {
        "REFERENCE_ID": "PY-TEST-001",
        "list": "EU,OFAC",
        "entity_query": search_term,
        "country_query": "",
        "fuzz_threshold": FIXED_COMPLIANCE_THRESHOLD,
        "token": BEARER_TOKEN
    }

    try:
        response = requests.post(
            CLOUD_URL,
            json=payload,
            timeout=10
        )

        if response.status_code == 401:
            raise HTTPException(status_code=401, detail="Invalid or expired token.")
        if response.status_code == 403:
            raise HTTPException(status_code=403, detail="Access denied or usage quota exceeded.")
        if response.status_code != 200:
            raise HTTPException(status_code=response.status_code, detail="Cloud search service returned an error.")

        raw_data = response.json()
        
        # Standardize structural mapping cleanly so frontend index.html can parse it safely
        extracted_matches = []
        if isinstance(raw_data, list):
            extracted_matches = raw_data
        elif isinstance(raw_data, dict) and "matches" in raw_data:
            extracted_matches = raw_data["matches"]

        return {
            "query": search_term,
            "count": len(extracted_matches),
            "matches": extracted_matches
        }

    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="Cloud search service timed out.")
    except requests.exceptions.ConnectionError:
        raise HTTPException(status_code=503, detail="Unable to connect to the Cloud search service.")
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=503, detail=f"Unable to reach Cloud search service: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)