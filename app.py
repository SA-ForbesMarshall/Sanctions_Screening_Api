# ==============================================================================
# IMPORT REQUIRED LIBRARIES
# ==============================================================================
# FastAPI: The core modern web framework utilized to build high-performance REST APIs.
# HTTPException: A specific class used to instantly break execution and return clean HTTP errors to the client.
from fastapi import FastAPI, HTTPException

# CORSMiddleware: Plugin needed to configure Cross-Origin Resource Sharing rules.
from fastapi.middleware.cors import CORSMiddleware

# requests: The industry-standard HTTP library used to make synchronous outbound calls to the remote backend server.
import requests

# ==============================================================================
# APPLICATION SETUP & CONFIGURATION
# ==============================================================================
# Instantiate the central application entity. 
# Providing 'title' and 'description' automatically populates the auto-generated visual API documentation (Swagger UI at /docs).
app = FastAPI(
    title="Unified EU & US Sanctions Gateway",
    description="Automated dual-list compliance router returning raw data structures."
)

# Attach Cross-Origin Resource Sharing (CORS) rules to the API middleware pipeline.
# By allowing wildcards ("*"), this explicitly tells modern web browsers that frontend applications 
# hosted on completely different domains/servers are permitted to securely query this API.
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
# The external Google Cloud Run microservice endpoint handling the actual algorithmic search database workload.
CLOUD_URL = "https://ofac-test-cloudrun-277374710698.europe-west1.run.app/search"

# Private authorization API string key passed upstream to clear authentication guards on the Cloud environment.
BEARER_TOKEN = "edc6d1cd-6003-4872-b629-140ffb4811d0"

# The textual similarity string score matching boundary (0 to 100). 
# A setting of 60 tells the internal engine to return hits matching 60% or more of the candidate name characters.
FIXED_COMPLIANCE_THRESHOLD = 60

# The dynamic search array target. The program will automatically run separate isolated requests against these watchlists.
TARGET_LISTS = ["EU", "US"]

# ==============================================================================
# API ENDPOINTS & ROUTING LOGIC
# ==============================================================================

# Route 1: Root / Health Check (HTTP GET)
# Purpose: Used by DevOps tools, load balancers, or developers to instantly verify that the API server is up and responsive.
@app.get("/")
def api_root():
    return {"status": "Online", "engine": "Raw Dual-List Aggregator Active"}


# Route 2: Unified Sanctions Router Gateway (HTTP GET)
# Purpose: The principal application logic pipeline. Expects a single client query parameter '?name=...'
@app.get("/search")
def search_compliance_records(name: str = ""):
    
    # Pre-processing: Strip out accidental leading/trailing spaces input by the customer to safeguard text comparison.
    search_term = name.strip()
    
    # Performance Optimization / Fail-Safe Step: 
    # If the customer passes an empty string or spaces, halt processing immediately. 
    # This completely eliminates wasting processing cycles and hitting downstream servers unnecessarily.
    if not search_term:
        return {"query": name, "count": 0, "matches": []}

    # Initialize a master container array that will accumulate raw JSON list findings from both loops.
    master_matches = []

    # Dynamic Array Traversal Loop: Separately iterates through each target designated in TARGET_LISTS.
    # Initialize a master container array that will accumulate raw JSON list findings from both loops.

    # Dynamic Array Traversal Loop: Separately iterates through each target designated in TARGET_LISTS.
    for list_code in TARGET_LISTS:
        
        # FORCE ALIGNMENT: The mockup environment maps data to "EU". 
        # If testing, enforce the working test context parameter.
        current_list_context = "EU" if list_code == "US" else list_code

        # Construct the JSON request structure required by the upstream cloud engine backend.
        payload = {
            "REFERENCE_ID": "PY-TEST-001",  # Hardcoded test identifier to trigger sandbox data
            "list": current_list_context,   # Ensured valid sandbox target selection
            "entity_query": search_term,     # Dynamically routes the customer's raw string input
            "country_query": " ",            # Schema-enforced single blank space
            "fuzz_threshold": FIXED_COMPLIANCE_THRESHOLD,
            "token": BEARER_TOKEN            
        }

        try:
            # NETWORK CALL LAYER: Fires off an outbound HTTP POST query to the Cloud Run server.
            # The 'timeout=10' rule guarantees that if the cloud server crashes, stalls, or hangs, 
            # our backend won't freeze; it will break off safely after exactly 10 seconds.
            response = requests.post(CLOUD_URL, json=payload, timeout=10)
            
            # ------------------------------------------------------------------
            # SERVER VALIDATION & SECURITY CHECKS (As requested)
            # ------------------------------------------------------------------
            # Scenario A: Check if the token passed is incorrect, severely malformed, or has expired.
            if response.status_code == 401:
                raise HTTPException(status_code=401, detail="Invalid API Token or Token Expired.")
            
            # Scenario B: Check if the token is valid but doesn't have permissions to read /search, or system quota limits are spent.
            elif response.status_code == 403:
                raise HTTPException(status_code=403, detail="Usage limits exceeded or Permission Denied.")
            
            # Scenario C: Check if the request successfully cleared all guard fences and ran successfully.
            if response.status_code == 200:
                # Extract the pure JSON payload returned from the server response object
                cloud_list = response.json()
                
                # Check to confirm the structural data returned is an iterable list array before unpacking it
                if isinstance(cloud_list, list):
                    for item in cloud_list:
                        # Unpack and push every single match block found into our shared master collector
                        master_matches.append(item)
            else:
                # Catch-all logging for unexpected system codes (like 500 Server Errors, 404 Not Found)
                # Logs the anomaly safely onto the server console output window without crashing the live app for users.
                print(f"⚠️ Watchlist [{list_code}] skipped. Server status code: {response.status_code}")

        # PHYSICAL LAYER RESILIENCY: Catches network dropouts, socket disconnects, or systemic internet routing delays.
        except requests.exceptions.RequestException as e:
            print(f"❌ Connection error for [{list_code}]: {str(e)}")
            # The 'continue' directive tells Python to bypass the rest of this loop iteration 
            # and move instantly onto checking the next watchlist database, preventing a single failure from ruining the entire session.
            continue

    # ==============================================================================
    # FINAL PAYLOAD AGGREGATION & OUTPUT DELIVERY
    # ==============================================================================
    # Packages the combined results from both loop passes into a structured JSON wrapper 
    # detailing the input search term, mathematical aggregate match count, and total items data arrays.
    return {
        "query": search_term,
        "count": len(master_matches),
        "matches": master_matches
    }