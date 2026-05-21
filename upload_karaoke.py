import os
import requests
import time

API_TOKEN = "437af283a43b3f0d738655c7a2d96f15b81155f7"
USERNAME = "projectaura"
DOMAIN = f"{USERNAME}.pythonanywhere.com"
API_BASE_FILE = f"https://www.pythonanywhere.com/api/v0/user/{USERNAME}/files/path"
API_BASE = f"https://www.pythonanywhere.com/api/v0/user/{USERNAME}"
HEADERS = {"Authorization": f"Token {API_TOKEN}"}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_BASE = f"/home/{USERNAME}/aura_karaoke"

def upload_file(local_path, remote_path):
    url = f"{API_BASE_FILE}{remote_path}"
    with open(local_path, 'rb') as f:
        resp = requests.post(url, headers=HEADERS, files={"content": f})
    return resp.status_code, resp.text

def configure_wsgi():
    print("\nConfiguring WSGI...")
    wsgi_content = f"""import sys
sys.path.insert(0, '{REMOTE_BASE}')
from app import app as application
"""
    wsgi_path = f"/var/www/{USERNAME.lower()}_pythonanywhere_com_wsgi.py"
    url = f"{API_BASE_FILE}{wsgi_path}"
    resp = requests.post(url, headers=HEADERS, files={
        "content": ("wsgi.py", wsgi_content.encode('utf-8'))
    })
    return resp.status_code in (200, 201)

def reload_webapp():
    print("\nReloading web app...")
    url = f"{API_BASE}/webapps/{DOMAIN}/reload/"
    resp = requests.post(url, headers=HEADERS)
    return resp.status_code == 200

if __name__ == '__main__':
    print("=" * 60)
    print("Uploading Aura Karaoke Web to PythonAnywhere...")
    print("=" * 60)
    
    # 1. Upload Core Files
    for file in ["app.py", "state.py"]:
        print(f"Uploading {file}...")
        status, text = upload_file(os.path.join(BASE_DIR, file), f"{REMOTE_BASE}/{file}")
        print(f"  Status: {status}")
        
    # 2. Upload Templates
    print("\nUploading Templates...")
    template_dir = os.path.join(BASE_DIR, "templates")
    for file in os.listdir(template_dir):
        if file.endswith(".html"):
            status, text = upload_file(os.path.join(template_dir, file), f"{REMOTE_BASE}/templates/{file}")
            print(f"  {file}: {status}")

    # 3. Upload Static files
    print("\nUploading Static files...")
    static_dir = os.path.join(BASE_DIR, "static")
    if os.path.exists(static_dir):
        for file in os.listdir(static_dir):
            if os.path.isfile(os.path.join(static_dir, file)):
                status, text = upload_file(os.path.join(static_dir, file), f"{REMOTE_BASE}/static/{file}")
                print(f"  {file}: {status}")
                
    # 4. Configure WSGI & Reload
    configure_wsgi()
    reload_webapp()
    
    print("\n" + "=" * 60)
    print(f"Deployment complete! Visit: https://{DOMAIN}")
    print("=" * 60)
