"""`python -m fights.web`: the replay viewer's command line (server.main())."""

import sys

from fights.web.server import main

if __name__ == "__main__":
    sys.exit(main())
