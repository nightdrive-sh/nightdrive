#!/usr/bin/env python3
"""firewall (#4543): turned on only where there is none, with the ports in use left open, and never over a firewall or
rules of the user's own. systemctl, sudo, nft, ss, rpm, dnf and firewalld's commands are stand-ins in PATH that log what
would be run, so nothing touches the real firewall."""
import os, subprocess, tempfile, unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "firewall")
SYSTEMCTL = '''#!/bin/bash
for u in $ON; do [[ "$*" == *is-active*" $u.service" ]] && exit 0; done
[[ "$*" == *list-unit-files*firewalld* && -n ${INSTALLED:-} ]] && echo "firewalld.service disabled enabled"
[[ "$*" == "enable --now"* ]] && { echo "systemctl $*" >> "$LOG"; exit 0; }
[[ "$*" == *list-unit-files* ]]
'''
TAILSCALE = '''table ip filter {
\tchain ts-input {
\t\tiifname != "tailscale0" ip saddr 100.64.0.0/10 counter packets 0 bytes 0 drop
\t}

\tchain INPUT {
\t\ttype filter hook input priority filter; policy accept;
\t\tcounter packets 10 bytes 100 jump ts-input
\t}
}
'''
OWN = '''table inet mine {
\tchain input {
\t\ttype filter hook input priority filter; policy accept;
\t\ttcp dport 25 drop
\t}
}
'''
SS = '''tcp LISTEN 0 4096 0.0.0.0:80 0.0.0.0:*
tcp LISTEN 0 4096 [::]:80 [::]:*
tcp LISTEN 0 4096 0.0.0.0:222 0.0.0.0:*
tcp LISTEN 0 4096 0.0.0.0:22 0.0.0.0:*
tcp LISTEN 0 4096 127.0.0.1:631 0.0.0.0:*
udp UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:*
udp UNCONN 0 0 0.0.0.0:5353 0.0.0.0:*
udp UNCONN 0 0 0.0.0.0:111 0.0.0.0:*
'''


class Firewall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.dir = tmp.name; self.log = self.dir + "/log"
        stand_ins = {"systemctl": SYSTEMCTL, "rpm": "#!/bin/bash\nexit 1\n", "nft": '#!/bin/bash\nprintf %s "$RULES"\n',
                     "ss": '#!/bin/bash\nprintf %s "$SS"\n',
                     # What root would do to /etc is only logged; nft's rules are read for real
                     "sudo": '#!/bin/bash\ncase $1 in nft) exec "$@" ;; systemctl) exec "$@" ;; '
                             'sed|test) exit 1 ;; *) echo "$*" >> "$LOG" ;; esac\n'}
        for name, text in stand_ins.items():
            with open(f"{self.dir}/{name}", "w") as f: f.write(text)
            os.chmod(f"{self.dir}/{name}", 0o755)

    def run_(self, *args, on="", rules="", installed=""):
        env = {**os.environ, "PATH": self.dir + ":" + os.environ["PATH"], "LOG": self.log, "ON": on, "RULES": rules,
               "SS": SS, "INSTALLED": installed}
        return subprocess.run([SCRIPT, *args], env=env, capture_output=True, text=True)

    def logged(self):
        try:
            with open(self.log) as f: return f.read()
        except FileNotFoundError: return ""

    def test_status(self):
        for on, installed, want in (("", "", "none"), ("firewalld", "1", "firewalld"), ("", "1", "off"),
                                    ("ufw", "", "other ufw"), ("nftables", "1", "other nftables")):
            self.assertEqual(self.run_("status", on=on, installed=installed).stdout.strip(), want)

    def test_ports_in_use(self):
        self.assertEqual(self.run_("in-use").stdout, "80/tcp 111/udp 222/tcp")

    def test_on_where_there_is_none_keeps_the_ports_in_use(self):
        for rules in ("", TAILSCALE):
            open(self.log, "w").close()
            r = self.run_("on", rules=rules)
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = self.logged().splitlines()
            self.assertIn("dnf install -y firewalld", lines)
            start = lines.index("systemctl enable --now firewalld.service")
            for p in ("80/tcp", "222/tcp"):     # sshd's own port too, before it starts
                self.assertLess(lines.index(f"firewall-offline-cmd -q --zone=FedoraWorkstation --add-port={p}"), start)

    def test_never_over_the_users_own(self):
        for kw in ({"on": "ufw"}, {"rules": OWN}, {"rules": OWN.replace("tcp dport 25 drop", "jump mychain")},
                   {"rules": OWN.replace("policy accept", "policy drop")}):
            r = self.run_("on", **kw)
            self.assertEqual(r.returncode, 3, kw)
            self.assertEqual(self.logged(), "", kw)


if __name__ == "__main__":
    unittest.main()
