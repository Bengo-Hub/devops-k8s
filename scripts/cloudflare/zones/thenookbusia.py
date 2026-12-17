"""thenookbusia.com: The Nook Busia BnB (client domain, zone in the same Cloudflare account).

Mail is hosted on our Stalwart server (domain added 2026-12-17 through email-provisioner). The zone has
one sender, so SPF allows the MX only. The client uses thenookbusia@gmail.com for now (owner,
2026-12-17), so nothing sends from this domain yet; the mail records stay, which also stops others
from sending in its name.

The web hosts serve the-nook (apps/the-nook) through the cluster ingress. They are DNS-only so
cert-manager can issue the certificate.
"""

from cflib.cluster import ORIGIN

ZONE_NAME = "thenookbusia.com"
APEX = ZONE_NAME

# Public signing keys, copied from the live x:Domain/get dnsZoneFile. Update them if Stalwart rotates
# to a new selector.
DKIM = {
    "v1-ed25519-20261217": (
        '"v=DKIM1; k=ed25519; h=sha256; p=Tejq8yam62ul/fwjUILClaFrB+pw/S+T30FODJY6LCo="'
    ),
    "v1-rsa-20261217": (
        '"v=DKIM1; k=rsa; h=sha256; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEArkL/oo'
        'nRZ9R9tTJy2lIYrznT4Mj1M89vQNd8dTlg88SWHNOzue17tVR54SXYXj8/qUlEx6TGw84qD/5s7DDr'
        'TxnOjCHqxiPwDkCtxBHhMyHy1swRdMuy06OvUTM0DBvX6gws9kgYQUkMLpyWWoiiYUOWeFAlerKucO'
        'zCT+GvwqbNyDAbantP7aJlOXoUYF2lbvqEDBMfoDZpRUJvK8OcgJAVbMkP9d2GZ3mUvLGzGoWwSuNW'
        'WPyND17KKZ2XAxqPSaz8EEUtVAPN+nQLfO07Dlh6KHJIoWEK/wpc1rwxG1A9AKvpohDF4DOq7+bv2a'
        'HhLZ18mC9IyP+QOs48Z9uj7QIDAQAB"'
    ),
}


WEB_HOSTS = ["@", "www"]


def desired_records():
    recs = [{"type": "A", "name": h, "content": ORIGIN, "proxied": False,
             "comment": "the-nook (scripts/cloudflare/zones/thenookbusia.py)"} for h in WEB_HOSTS]
    recs += [
        {"type": "MX", "name": "@", "content": "mx1.codevertexafrica.com", "priority": 10},
        {"type": "TXT", "name": "@", "content": '"v=spf1 mx -all"'},
        # Quarantine first. Move to p=reject after two clean weeks of reports.
        {"type": "TXT", "name": "_dmarc",
         "content": '"v=DMARC1; p=quarantine; adkim=r; aspf=r; rua=mailto:postmaster@thenookbusia.com"'},
        {"type": "TXT", "name": "_smtp._tls",
         "content": '"v=TLSRPTv1; rua=mailto:postmaster@thenookbusia.com"'},
    ]
    recs += [{"type": "TXT", "name": f"{s}._domainkey", "content": v} for s, v in DKIM.items()]
    return recs


# Filled in only after the site is live and its certificates are issued.
PROXIED_HOSTS = []
PROXIED_CNAMES = []
DNS_ONLY_PERMANENT = set()
