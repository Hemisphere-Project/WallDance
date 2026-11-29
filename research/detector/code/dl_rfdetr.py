import rfdetr, sys
for n in sys.argv[1:]:
    try:
        m=getattr(rfdetr,n)(device="cpu"); print("OK",n)
    except Exception as e: print("FAIL",n,repr(e)[-200:])
