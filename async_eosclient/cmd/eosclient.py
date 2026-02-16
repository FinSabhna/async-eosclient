# Copyright 2026 FinSabhna, Erno Kuvaja.
# All Rights Reserved.
#
#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.

"""
Command-line interface to interact with eos-cloud.de.
"""

import argparse
import configparser
import copy
import os
from pathlib import Path
import pprint
import sys

from oslo_utils import encodeutils

import async_eosclient


class EOSCloudShell(object):
    """EOS Cloud API Client"""

    def get_parser(self):
        parser = argparse.ArgumentParser(
            prog='async_eosclient',
            description=__doc__.strip(),
            epilog='Try "eosclient --help" for help',
            formatter_class=HelpFormat,
        )

        parser.add_argument('-d', '--debug',
                            default=False,
                            action='store_true',
                            help="Super verbose for debugging.")
        parser.add_argument('-v', '--verbose',
                            default=False,
                            action='store_true',
                            help='Verbose output of what is going on.')
        parser.add_argument('-c', '--config',
                            default=str(
                                Path.home()) + '/.config/async_eosclient.ini',
                            help='Config file to be used instead of cmd args.')
        parser.add_argument('-u', '--user',
                            default=None,
                            dest='api_user',
                            help='Username for eos-cloud.de')
        parser.add_argument('-p', '--password',
                            default=None,
                            dest='api_password',
                            help='Password to authenticate with.')
        parser.add_argument('-t', '--token',
                            default=None,
                            dest='api_token',
                            help='Authentication token for eos-cloud.de')
        parser.add_argument('-e', '--endpoints',
                            default="https://api.harvia.io/endpoints",
                            dest='api_endpoints',
                            help='Uri to the cloud api endpoints.')
        parser.add_argument('-V', '--version',
                            action='version',
                            version=async_eosclient.__version__)
        return parser

    def main(self, argv):
        parser = self.get_parser()
        argv_initial = copy.deepcopy(argv)
        (options, args) = parser.parse_known_args(argv_initial)
        if os.access(options.config, os.R_OK):
            config = configparser.ConfigParser()
            config.read(options.config)
            parser.set_defaults(**config['default'])
            (options, args) = parser.parse_known_args(argv)
        if options.debug:
            async_eosclient.DEBUG = True
            self.pp = pprint.PrettyPrinter(width=60,
                                           underscore_numbers=True)
            self.pp.pprint(options)
        if options.verbose:
            async_eosclient.VERBOSE = True

        if not (options.api_user and
                options.api_password) and not options.api_token:
            parser.print_help()
            fail("No API credentials provided.")


class HelpFormat(argparse.HelpFormatter):
    def start_section(self, heading):
        heading = '%s%s' % (heading[0].upper(), heading[1:])
        super(HelpFormat, self).start_section(heading)


def fail(e, exitcode=99):
    sys.stderr.write("ERROR: %s\n" % str(e))
    sys.exit(exitcode)


def main():
    try:
        argv = [encodeutils.safe_decode(arg) for arg in sys.argv[1:]]
        EOSCloudShell().main(argv)
    except KeyboardInterrupt:
        fail("... EOSClient interrupted by user", exitcode=130)
    except Exception as e:
        fail(e)


if __name__ == '__main__':
    main()
