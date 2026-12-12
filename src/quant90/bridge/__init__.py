"""Bridge between the private research engine and the QUANT90 website app (Base44).

The engine pushes research records and settlement evidence; the app owns review, scheduling decisions and the public
page. Every message is signed (HMAC-SHA256) and every action is idempotent. Nothing here places or executes a wager."""
