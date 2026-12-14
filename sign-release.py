"""Sign locally using the enrolled publisher and an encrypted key."""
import argparse
import getpass
import pathlib
import updater

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', type=pathlib.Path)
    parser.add_argument('package', type=pathlib.Path)
    args = parser.parse_args()
    print(updater.sign_package(args.key, args.package, getpass.getpass(),
                               updater.ROOT / updater.TRUST_FILE))
