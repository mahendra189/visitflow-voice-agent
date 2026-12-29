"""Retry only the project-owned synthetic database audit queue."""
from src.store import Store
s=Store("postgresql://127.0.0.1:55432/shramii_demo","mongodb://127.0.0.1:57017")
try:print("Delivered",s.deliver_pending(),"events; pending",s.pending_count())
finally:s.close()
