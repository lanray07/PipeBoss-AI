"""Add review navigation only to a separate unsigned Debug Info.plist copy."""
import argparse
import copy
import plistlib
from pathlib import Path


def review_info(original):
    result = copy.deepcopy(original)
    result.setdefault('CFBundleURLTypes', []).append({
        'CFBundleURLName': 'PipeBossUnsignedVisualReview',
        'CFBundleURLSchemes': ['pipeboss-capture'],
    })
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        raise ValueError('Cannot modify the shipping Info.plist in place')
    with args.source.open('rb') as source:
        info = review_info(plistlib.load(source))
    with args.output.open('wb') as output:
        plistlib.dump(info, output)
