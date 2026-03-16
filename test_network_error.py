"""Test network error handling when backend is down."""
import subprocess
import time
import requests
import signal
import os
import sys

def find_server_pid():
    """Find the PID of the server on port 3000."""
    try:
        result = subprocess.run(
            ['python', '-c', '''
import socket
import struct

# Try to connect to port 3000 to confirm it's up
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(2)
result = s.connect_ex(('127.0.0.1', 3000))
s.close()
print("PORT_OPEN" if result == 0 else "PORT_CLOSED")
'''],
            capture_output=True, text=True, timeout=5
        )
        print(f"Port check: {result.stdout.strip()}")
    except Exception as e:
        print(f"Port check failed: {e}")

if __name__ == '__main__':
    find_server_pid()

    # Verify server is running
    try:
        r = requests.get('http://localhost:3000/api/health', timeout=3)
        print(f"Server status: {r.json()}")
    except Exception as e:
        print(f"Server not running: {e}")
