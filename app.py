# ==============================================================================
# IMPORT REQUIRED LIBRARIES
# ==============================================================================
# FastAPI & Core Tools: Modern web framework components for building REST APIs and managing errors.
from fastapi import FastAPI, HTTPException
# CORSMiddleware: Configuration utility to handle Cross-Origin Resource Sharing security boundaries.
from fastapi.middleware.cors import CORSMiddleware
# FileResponse: Utility used to securely read and serve local static HTML/CSS assets over the web.
from fastapi.responses import FileResponse
# requests: The HTTP library used to handle outbound data streams to the remote cloud server.
import requests

# ==============================================================================
# APPLICATION SETUP & CONFIGURATION
# ==============================================================================
# Instantiate the central application entity and configure auto-generated documentation meta tags.
app = FastAPI(
    title="Unified EU & US Sanctions Gateway",
    description="Automated dual-list compliance router returning raw data structures."
)

# Attach Cross-Origin Resource Sharing (CORS) rules to the API middleware pipeline.
# Allows external frontend applications on different host networks to query data smoothly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # Allows web traffic coming from any origin domain
    allow_credentials=True,    # Permits cookies/authentication items to pass across different domains
    allow_methods=["*"],       # Authorizes all standard and custom HTTP verbs (GET, POST, OPTIONS, etc.)
    allow_headers=["*"],       # Permits any client-side custom headers to safely bridge over
)

# ==============================================================================
# GLOBAL CONSTANTS & EXTERNAL ENDPOINT SECURE SCHEMAS
# ==============================================================================
# The external Google Cloud Run microservice endpoint handling the database search logic.
CLOUD_URL = "https://ofac-test-cloudrun-277374710698.europe-west1.run.app/search"

# Private authorization API string key passed upstream to clear authentication guards.
BEARER_TOKEN = "edc6d1cd-6003-4872-b629-140ffb4811d0"

# Textual similarity matching limit (0 to 100). Adjusted to match Oracle production strictness (85%).
FIXED_COMPLIANCE_THRESHOLD = 85

# The dynamic watchlist array targets. 
TARGET_LISTS = ["EU", "US"]

# ==============================================================================
# FRONTEND INTERFACE ROUTER
# ==============================================================================
# Explicitly mapping the base URL path "/" to trigger your visual dark template dashboard.
# Handled above the paths to ensure prioritized loading; hidden from Swagger via include_in_schema=False.
@app.get("/", include_in_schema=False)
def serve_dashboard_interface():
    # Points directly to the relative directory path where your dashboard code resides
    return FileResponse("templates/index.html")

# ==============================================================================
# API ENDPOINTS & ROUTING LOGIC
# ==============================================================================
# Route 1: Health Check (HTTP GET)
# Purpose: Instantly verifies that the API server instance is up, running, and accessible.
@app.get("/status", include_in_schema=True)
def api_status():
    return {"status": "Online", "engine": "Raw Dual-List Aggregator Active"}

# Route 2: Unified Sanctions Router Gateway (HTTP GET)
# Purpose: Main backend processing route. Expects a single client query parameter '?name=...'
@app.get("/search")
def search_compliance_records(name: str = ""):
    
    # Pre-processing: Strip out accidental leading/trailing spaces input by the customer.
    search_term = name.strip()
    
    # Performance Optimization: If the user passes an empty query, halt processing immediately.
    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    # Initialize a master container array that will accumulate raw JSON list findings from both loops.
    master_matches = []

    # Dynamic Array Traversal Loop: Separately iterates through each target designated in TARGET_LISTS.
    for list_code in TARGET_LISTS:
        
        # Construct the JSON request structure required by the upstream cloud engine backend.
        # Mockup "EU" redirect override removed to allow genuine list values ("EU" and "US") to pass.
        payload = {
            "REFERENCE_ID": "PY-TEST-001",  # Hardcoded test identifier to trigger sandbox data
            "list": list_code,               # Passes "EU" or "US" dynamically over real production paths
            "entity_query": search_term,     # Dynamically routes the customer's raw string input
            "country_query": " ",            # Schema-enforced single blank space
            "fuzz_threshold": FIXED_COMPLIANCE_THRESHOLD,
            "token": BEARER_TOKEN            
        }

        try:
            # NETWORK CALL LAYER: Fires off an outbound HTTP POST query to the Cloud Run server.
            # Implements a safe 10-second request isolation timeout barrier.
            response = requests.post(CLOUD_URL, json=payload, timeout=10)
            
            # ------------------------------------------------------------------
            # SERVER VALIDATION & SECURITY CHECKS
            # ------------------------------------------------------------------
            # Scenario A: Check if the token passed is incorrect, severely malformed, or has expired.
            if response.status_code == 401:
                raise HTTPException(status_code=401, detail="Invalid API Token or Token Expired.")
            
            # Scenario B: Check if the token lacks permissions or system quota limits are spent.
            elif response.status_code == 403:
                raise HTTPException(status_code=403, detail="Usage limits exceeded or Permission Denied.")
            
            # Scenario C: Check if the request successfully cleared all guard fences and ran successfully.
            if response.status_code == 200:
                cloud_list = response.json()
                
                # Check to confirm the structural data returned is an iterable list array before unpacking it
                if isinstance(cloud_list, list):
                    for item in cloud_list:
                        # Push every match block found into our shared master collector
                        master_matches.append(item)
            else:
                # Catch-all logging for unexpected system codes (like 500 Server Errors, 404 Not Found)
                print(f"⚠️ Watchlist [{list_code}] skipped. Server status code: {response.status_code}")

        # PHYSICAL LAYER RESILIENCY: Catches network dropouts, socket disconnects, or routing delays.
        except requests.exceptions.RequestException as e:
            print(f"❌ Connection error for [{list_code}]: {str(e)}")
            # Skip this current loop iteration and move instantly onto checking the next watchlist database.
            continue

    # ==============================================================================
    # FINAL PAYLOAD AGGREGATION & OUTPUT DELIVERY
    # ==============================================================================
    return {
        "query": search_term,
        "count": len(master_matches),
        "matches": master_matches
    }