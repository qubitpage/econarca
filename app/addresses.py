"""USDC addresses a citizen keeps on file for the day real money is enabled. Econarca never holds their keys and sends nothing to them
during the pilot: they are a list the citizen manages (add, label, remove), checked only for the right shape for each network."""
import re

NETWORKS = {"base": "Base", "ethereum": "Ethereum", "polygon": "Polygon", "arbitrum": "Arbitrum", "optimism": "Optimism", "solana": "Solana"}
EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")
SOL = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
MAX = 10


def check(network, address):
    a = (address or "").strip()
    if network not in NETWORKS:
        raise ValueError("Choose the network of the address.")
    if (network == "solana" and not SOL.match(a)) or (network != "solana" and not EVM.match(a)):
        raise ValueError("This does not look like an address on that network. Copy it again from your wallet app.")
    return a


def add(c, uid, network, address, label):
    a = check(network, address)
    if c.execute("SELECT COUNT(*) AS n FROM usdc_addresses WHERE user_id=%s AND NOT removed", (uid,)).fetchone()["n"] >= MAX:
        raise ValueError("Ten addresses at most. Remove one first.")
    if c.execute("SELECT 1 FROM usdc_addresses WHERE user_id=%s AND lower(address)=lower(%s) AND network=%s AND NOT removed", (uid, a, network)).fetchone():
        raise ValueError("This address is already on your list.")
    c.execute("INSERT INTO usdc_addresses(user_id, network, address, label) VALUES (%s,%s,%s,%s)", (uid, network, a, (label or "").strip()[:60]))


def remove(c, uid, aid):
    if not c.execute("UPDATE usdc_addresses SET removed=true WHERE id=%s AND user_id=%s AND NOT removed RETURNING id", (aid, uid)).fetchone():
        raise ValueError("This address is not on your list.")


def mine(c, uid):
    return c.execute("SELECT * FROM usdc_addresses WHERE user_id=%s AND NOT removed ORDER BY id", (uid,)).fetchall()