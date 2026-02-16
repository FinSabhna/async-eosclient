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
import asyncio
import configparser
import copy
import json
import os
from pathlib import Path
import pprint
import sys

from oslo_utils import encodeutils

import async_eosclient
from async_eosclient.client import eoscloud


class EOSCloudShell(object):
    """EOS Cloud API Client"""

    def __init__(self):
        self.commands = {'GET-TOKENS': self.get_tokens,
                         'REVOKE-TOKENS': self.revoke_tokens,
                         'GET-DEVICES': self.get_devices,
                         'GET-STATE': self.get_state}

    def get_parser(self):
        parser = argparse.ArgumentParser(
            prog='eosclient',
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
                            help=('Authentication refresh token for '
                                  'eos-cloud.de'))
        parser.add_argument('-e', '--endpoints',
                            default="https://api.harvia.io/endpoints",
                            dest='api_endpoints',
                            help='Uri to the cloud api endpoints.')
        parser.add_argument('-s', '--no-session',
                            default=False,
                            action='store_true',
                            help='Do not store session cache.')
        parser.add_argument('-V', '--version',
                            action='version',
                            version=async_eosclient.__version__)
        return parser

    def _can_we_proceed(self, options):
        if not options.no_session:
            try:
                with open(options.scache_file) as sf:
                    scache = json.load(sf)
                    if (scache.get('rest_base_url') and
                            scache.get('tokens', {}).get('refreshToken') and
                            scache.get('user')):
                        if options.debug or options.verbose:
                            print('We can proceed with cache')
                        return True
            except Exception as e:
                if options.debug:
                    print(e)
                else:
                    pass
        if (not options.api_user or (not options.api_password and
                                     not options.api_token)):
            return False
        if options.debug or options.verbose:
            print("We can proceed with creds")
        return True

    async def get_tokens(self, api, args):
        tokens = await api.get_tokens()
        pp = pprint.PrettyPrinter(width=75,
                                  underscore_numbers=True)
        print("Here's your tokens")
        pp.pprint(tokens)

    async def revoke_tokens(self, api, args):
        resp = await api.revoke_tokens()
        if resp.get('success'):
            print("Tokens revoked")
        else:
            print("Seems like we had no token to revoke")

    async def get_devices(self, api, args):
        resp = await api.get_devices()
        pp = pprint.PrettyPrinter(width=75,
                                  underscore_numbers=True)
        print("We got the following device list from EOSCloud")
        pp.pprint(resp)

    async def get_state(self, api, args):
        resp = await api.get_device_state(args[0])
        pp = pprint.PrettyPrinter(width=75,
                                  underscore_numbers=True)
        print("We got the following state report")
        pp.pprint(resp)

    async def main(self, argv):
        parser = self.get_parser()
        argv_initial = copy.deepcopy(argv)
        (options, args) = parser.parse_known_args(argv_initial)
        if os.access(options.config, os.R_OK):
            config = configparser.ConfigParser()
            config.read(options.config)
            parser.set_defaults(**config['default'])
            (options, args) = parser.parse_known_args(argv)
        scache_f = str(Path.home()) + '/.local/eoscloud_session.json'
        if ((os.access(scache_f, os.R_OK) and
             os.access(scache_f, os.W_OK)) or
                os.access(scache_f[:-22], os.W_OK)):
            setattr(options, 'scache_file', scache_f)
        elif not options.no_session:
            fail(f"Session caching enabled but {scache_f} cannot be accessed")
        if options.debug:
            async_eosclient.DEBUG = True
            eoscloud.DEBUG = True
            self.pp = pprint.PrettyPrinter(width=60,
                                           underscore_numbers=True)
            self.pp.pprint(options)
            self.pp.pprint(args)
        if options.verbose:
            async_eosclient.VERBOSE = True
            eoscloud.VERBOSE = True

        if not self._can_we_proceed(options):
            parser.print_help()
            fail("No API credentials provided. Always require username "
                 "and (password or refresh token); or session cache")

        kwargs = {}
        kwargs['api_endpoints'] = options.api_endpoints
        kwargs['api_user'] = options.api_user
        kwargs['api_password'] = (options.api_password if
                                  options.api_password else "")
        kwargs['api_refresh_token'] = (options.api_token if
                                       options.api_token else "")
        kwargs['session_caching'] = False if options.no_session else True
        kwargs['scache_file'] = (options.scache_file if
                                 options.scache_file else "")
        api = eoscloud.EOSCloudAPI(**kwargs)
        if args[0].upper() in self.commands:
            command = args.pop(0).upper()
            await self.commands[command](api, args)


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
        asyncio.run(EOSCloudShell().main(argv))
    except KeyboardInterrupt:
        fail("... EOSClient interrupted by user", exitcode=130)
    except Exception as e:
        fail(e)


if __name__ == '__main__':
    main()
