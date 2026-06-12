import sqlite3
from fastapi import FastAPI, HTTPException

# Initialize the FastAPI app instance
app = FastAPI(
    title="Sanctions Search API",
    description="A live API to check customer names against EU and US sanctions lists.",
    version="1.0.0"
)

def search_customer_db(search_query: str):
    """Connects to SQLite and safely queries the sanctions table."""
    conn = sqlite3.connect("sanctions.db")
    cursor = conn.cursor()
    
    # Secure parameterized SQL query
    sql_query = "SELECT source, entity_type, name, country, program FROM sanctions_list WHERE name LIKE ?"
    formatted_query = f"%{search_query}%"
    
    cursor.execute(sql_query, (formatted_query,))
    rows = cursor.fetchall()
    conn.close()
    
    # Format the raw database rows into structured Python dictionaries
    results = []
    for row in rows:
        results.append({
            "source": row[0],
            "entity_type": row[1],
            "name": row[2],
            "country": row[3],
            "program": row[4]
        })
    return results

# --- Live Web Endpoints ---

@app.get("/")
def home():
    """Root endpoint providing a simple landing status."""
    return {
        "status": "Online",
        "message": "Welcome to the Sanctions API. Go to /docs to test your queries interactiveley."
    }

@app.get("/search")
def web_search(name: str):
    """
    Search Endpoint
    Example: http://127.0.0.1:8000/search?name=Saddam
    """
    if not name or len(name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Search query must be at least 2 characters long.")
        
    matches = search_customer_db(name.strip())
    
    return {
        "query": name,
        "count": len(matches),
        "matches": matches
    }