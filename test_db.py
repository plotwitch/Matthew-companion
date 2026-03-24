import os
import json

from config import FIREBASE_SERVICE_ACCOUNT_JSON

if FIREBASE_SERVICE_ACCOUNT_JSON:
    print("Found JSON credentials")
else:
    print("No JSON credentials found")
