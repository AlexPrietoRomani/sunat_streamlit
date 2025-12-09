
import sys
from datetime import date
from sunat_scraper import buscar_subpartidas, enviar_requerimiento

def test_search():
    print("--- Testing Search ---")
    term = "palta"
    print(f"Searching for '{term}'...")
    df = buscar_subpartidas(term)
    if not df.empty:
        print("Found results:")
        print(df.head())
        return df.iloc[0]["nro_partida"]
    else:
        print("No results found.")
        return None

def test_requirement(partida):
    if not partida:
        print("Skipping requirement test (no partida)")
        return
    
    print("\n--- Testing Requirement ---")
    d1 = date(2023, 1, 1)
    d2 = date(2023, 1, 5) # Short range
    print(f"Requesting for {partida} from {d1} to {d2}")
    
    res = enviar_requerimiento(partida, d1, d2, "DBF")
    print(f"Result OK: {res['ok']}")
    print(f"Result Req ID: {res['req_id']}")
    print("Result Message (snippet):")
    print(res['message'][:1000]) # Print more to see the HTML error
    return res

if __name__ == "__main__":
    # Test with hardcoded valid partida
    p = "0804400000" # Palta
    print(f"Testing with known Partida: {p}")
    test_requirement(p)
