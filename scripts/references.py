"""Only check public sources cited in the original research. No credentials."""

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def check(url: str) -> str:
    try:
        with urlopen(url, timeout=8) as response:
            return f"{response.status} {url}"
    except HTTPError as error:
        return f"{error.code} {url}"
    except (URLError, OSError) as error:
        return f"{error} {url}"


if __name__ == "__main__":
    links = set()
    for path in Path("docs").glob("0[1-4]-*.md"):
        links.update(re.findall(r"\((https://[^)]+)\)", path.read_text()))
    with ThreadPoolExecutor(5) as pool:
        for result in pool.map(check, sorted(links)):
            print(result)
