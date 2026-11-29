import sys
from ultralytics.utils.downloads import attempt_download_asset
for n in sys.argv[1:]:
    try:
        p=attempt_download_asset(n); print("OK",n,p)
    except Exception as e: print("FAIL",n,str(e)[-100:])
