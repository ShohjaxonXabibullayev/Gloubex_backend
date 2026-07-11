import urllib.request

url = "http://168.119.250.159:9000/gloubex-media/listings/70645a86-4a91-4809-b6b1-dd061d8cc104_1bdd663303094e2f8fc00e5058d0f7bc.jpg"
try:
    print("Fetching image:", url)
    with urllib.request.urlopen(url, timeout=5) as response:
        content = response.read()
        print("Success! Downloaded", len(content), "bytes")
except Exception as e:
    print("Error:", e)
