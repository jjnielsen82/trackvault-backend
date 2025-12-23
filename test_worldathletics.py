#!/usr/bin/env python3
"""
Test the worldathletics package to see what data we can get
"""
import worldathletics
import json

def test_package():
    print("Testing worldathletics package...")
    print(f"Version: {getattr(worldathletics, '__version__', 'unknown')}")
    print()

    # List available functions/methods
    print("Available functions:")
    for name in dir(worldathletics):
        if not name.startswith('_'):
            print(f"  - {name}")
    print()

    # Try to search for an athlete
    print("Searching for 'Jakob Ingebrigtsen'...")
    try:
        results = worldathletics.search("Jakob Ingebrigtsen")
        print(f"Found {len(results) if results else 0} results")
        if results:
            for r in results[:3]:
                print(f"  {r}")
    except Exception as e:
        print(f"Search error: {e}")
    print()

    # Try to get top lists
    print("Trying to get 1500m top list...")
    try:
        # Check what parameters the function accepts
        import inspect
        if hasattr(worldathletics, 'get_top_list'):
            sig = inspect.signature(worldathletics.get_top_list)
            print(f"get_top_list params: {sig}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_package()
