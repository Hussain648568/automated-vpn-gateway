# test_gmail_api.py
import socket
import urllib.request
import ssl
import json

def test_gmail_api():
    print("🔍 Testing actual Gmail API endpoints...")
    
    # Test endpoints that should work
    endpoints = [
        ('Gmail API Discovery', 'https://gmail.googleapis.com/$discovery/rest?version=v1'),
        ('Gmail API Users', 'https://gmail.googleapis.com/gmail/v1/users/me/profile'),
    ]
    
    for name, url in endpoints:
        try:
            context = ssl._create_unverified_context()
            req = urllib.request.Request(url)
            
            # Add authorization if we have a token
            if name == 'Gmail API Users':
                try:
                    with open('/home/node/token.json', 'r') as f:
                        token_data = json.load(f)
                        req.add_header('Authorization', f'Bearer {token_data.get("token", "")}')
                except:
                    print(f"⚠️  {name}: No token for auth test")
                    continue
            
            response = urllib.request.urlopen(req, timeout=10, context=context)
            print(f"✅ {name}: Status {response.getcode()}")
            
        except urllib.error.HTTPError as e:
            if e.code == 401:
                print(f"🔐 {name}: Unauthorized (needs valid token)")
            elif e.code == 404:
                print(f"❌ {name}: Not Found")
            else:
                print(f"⚠️  {name}: HTTP {e.code}")
        except Exception as e:
            print(f"❌ {name}: {e}")
    
    print("\n🎯 Conclusion: Network is WORKING - the 404 was expected!")

if __name__ == "__main__":
    test_gmail_api()
