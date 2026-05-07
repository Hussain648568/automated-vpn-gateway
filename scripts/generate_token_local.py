# generate_token_local.py - Run this on your LOCAL machine
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ['https://www.googleapis.com/auth/gmail.send']

# Make sure credentials.json is in the same directory
flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
creds = flow.run_local_server(port=0)  # This will open browser on your local machine

# Save token
with open('token.json', 'w') as token:
    token.write(creds.to_json())

print("✅ token.json generated! Now copy it to your container:")
print("docker cp token.json your-container-name:/home/node/")
