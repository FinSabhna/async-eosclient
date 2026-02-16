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
Async python API to interact with eos-cloud.de.
"""

import asyncio
import copy
import datetime
import json
import os
import pprint

import aiohttp

import async_eosclient


DEBUG = async_eosclient.DEBUG
VERBOSE = async_eosclient.VERBOSE
HEADERS = {'content-type': "application/json"}


class EOSCloudAPI():
    """EOSCloud API abstraction"""

    def __init__(self,
                 api_endpoints: str,
                 api_user: str,
                 api_password: str = "",
                 api_refresh_token: str = "",
                 session_caching: bool = False,
                 scache_file: str = ""):

        self.user = api_user
        self.password = api_password if api_password else None
        self.tokens = {}
        if api_refresh_token:
            self.tokens['refreshToken'] = api_refresh_token
        self.endpoints_uri = api_endpoints
        self.rest_base_url = None
        self.rest_device_url = None
        self.endpoints = None
        self.session_caching = session_caching
        self.scache_file = scache_file
        self.pp = pprint.PrettyPrinter(width=75,
                                       underscore_numbers=True)
        self.auth_headers = lambda: {**HEADERS,
                                     'Authorization':
                                     f"Bearer {self.tokens.get('idToken')}"}

    def _read_session_cache(self):
        if os.access(self.scache_file, os.R_OK):
            with open(self.scache_file) as scache_f:
                scache = json.load(scache_f)
                if DEBUG:
                    self.pp.pprint(scache)
                self.user = copy.copy(scache['user'])
                self.endpoints = copy.deepcopy(scache['endpoints'])
                self.rest_base_url = copy.copy(scache['rest_base_url'])
                self.rest_device_url = copy.copy(scache['rest_device_url'])
                self.endpoints_uri = copy.copy(scache['endpoints_uri'])
                self.tokens = copy.deepcopy(scache['tokens'])
                if type(self.tokens.get('expires_at')) == str:
                    self.tokens['expires_at'] = \
                        datetime.datetime.fromisoformat(
                            self.tokens['expires_at'])
            if DEBUG or VERBOSE:
                print(f"Session cache loaded from {self.scache_file}")
        elif DEBUG or VERBOSE:
            print(f"No file {self.scache_file} to load session cache from")

    def _write_session_cache(self):
        if (os.access(self.scache_file, os.W_OK) or
                os.access(self.scache_file[:-22], os.W_OK)):
            scache = {}
            scache['user'] = copy.copy(self.user)
            scache['endpoints'] = copy.deepcopy(self.endpoints)
            scache['rest_base_url'] = copy.copy(self.rest_base_url)
            scache['rest_device_url'] = copy.copy(self.rest_device_url)
            scache['endpoints_uri'] = copy.copy(self.endpoints_uri)
            scache['tokens'] = copy.deepcopy(self.tokens)
            if scache['tokens'].get("expires_at"):
                scache['tokens']['expires_at'] = str(self.tokens['expires_at'])
            if DEBUG:
                self.pp.pprint(scache)
            with open(self.scache_file, 'w') as scache_f:
                json.dump(scache, scache_f)
            if DEBUG or VERBOSE:
                print(f"Session cache written to {self.scache_file}")
        else:
            print(f"Do not have write access to {self.scache_file}")

    async def _get_endpoints(self):
        async with aiohttp.ClientSession() as session:
            async with session.get(self.endpoints_uri) as resp:
                if DEBUG or VERBOSE:
                    print(f"GET endpoints status: {resp.status}")
                endpoints = await resp.json()
                self.endpoints = endpoints.get("endpoints")
                if DEBUG:
                    print("EOSCloudAPI:_get_endpoints - endpoints")
                    self.pp.pprint(self.endpoints)
                self.rest_base_url = self.endpoints[
                    'RestApi']['generics']['https']
                self.rest_device_url = self.endpoints[
                    'RestApi']['device']['https']

    async def _get_tokens(self):
        if self.session_caching and not self.tokens:
            self._read_session_cache()
        if not self.rest_base_url:
            await self._get_endpoints()
        if self.valid_tokens():
            return
        if not self.valid_tokens() and self.tokens.get('refreshToken'):
            if VERBOSE:
                print('No valid tokens, refreshing')
            async with aiohttp.ClientSession() as session:
                refresh_auth = f"{self.rest_base_url}/auth/refresh"
                req_data = {'refreshToken': self.tokens['refreshToken'],
                            'email': self.user}
                async with session.post(refresh_auth,
                                        json=req_data,
                                        headers=HEADERS) as resp:
                    if DEBUG or VERBOSE:
                        print(f"POST auth/refresh status: {resp.status}")
                    tokens = await resp.json()
                    await asyncio.sleep(0)
                    if DEBUG:
                        print("EOSCloudAPI:_get_tokens - tokens")
                        self.pp.pprint(tokens)
                    for k, v in tokens.items():
                        if k == "expiresIn":
                            now = datetime.datetime.now(tz=datetime.UTC)
                            td = datetime.timedelta(seconds=int(v))
                            self.tokens['expires_at'] = now + td
                            continue
                        self.tokens[k] = v
        else:
            async with aiohttp.ClientSession() as session:
                auth = f"{self.rest_base_url}/auth/token"
                req_data = {'username': self.user,
                            'password': self.password}
                async with session.post(auth,
                                        json=req_data,
                                        headers=HEADERS) as resp:
                    if DEBUG or VERBOSE:
                        print(f"POST auth/token status: {resp.status}")
                    tokens = await resp.json()
                    await asyncio.sleep(0)
                    if DEBUG:
                        print("EOSCloudAPI:_get_tokens - tokens")
                        self.pp.pprint(tokens)
                    for k, v in tokens.items():
                        if k == "expiresIn":
                            now = datetime.datetime.now(tz=datetime.UTC)
                            td = datetime.timedelta(seconds=int(v))
                            self.tokens['expires_at'] = now + td
                            continue
                        self.tokens[k] = v
        if self.session_caching:
            self._write_session_cache()

    def valid_tokens(self):
        now = datetime.datetime.now(tz=datetime.UTC)
        td = datetime.timedelta(seconds=60)
        return True if now + td < self.tokens.get('expires_at', now) else False

    async def revoke_tokens(self):
        if self.session_caching and not self.tokens:
            self._read_session_cache()
        if not self.rest_base_url:
            await self._get_endpoints()
        if self.tokens.get('refreshToken'):
            async with aiohttp.ClientSession() as session:
                revoke_auth = f"{self.rest_base_url}/auth/revoke"
                req_data = {'refreshToken': self.tokens['refreshToken'],
                            'email': self.user}
                async with session.post(revoke_auth,
                                        json=req_data,
                                        headers=HEADERS) as resp:
                    if DEBUG or VERBOSE:
                        print(f"POST auth/revoke status: {resp.status}")
                    resp = await resp.json()
                    await asyncio.sleep(0)
                    if DEBUG:
                        print("EOSCloudAPI: revoke_tokens - success")
                        self.pp.pprint(resp)
                    if resp.get('success'):
                        self.tokens = {}
                        if os.access(self.scache_file, os.W_OK):
                            os.remove(self.scache_file)
                    return resp
        return {}

    async def get_tokens(self):
        await self._get_tokens()
        await asyncio.sleep(0)
        return self.tokens

    async def get_devices(self):
        if not self.valid_tokens():
            await self._get_tokens()
            await asyncio.sleep(0)
        async with aiohttp.ClientSession() as session:
            get_devices = f"{self.rest_device_url}/devices"
            params = {'MaxResults': 10}
            async with session.get(get_devices,
                                   params=params,
                                   headers=self.auth_headers()) as resp:
                if DEBUG or VERBOSE:
                    print(f"GET devices status: {resp.status}")
                resp = await resp.json()
                await asyncio.sleep(0)
                if DEBUG:
                    print("EOSCloudAPI: get_devices - success")
                    self.pp.pprint(resp)
                return resp

    async def get_device_state(self, dev_id, sub_id=None, cab_name=None):
        if not self.valid_tokens():
            await self._get_tokens()
            await asyncio.sleep(0)
        async with aiohttp.ClientSession() as session:
            get_state = f"{self.rest_device_url}/devices/state"
            params = {'deviceId': dev_id}
            if sub_id:
                params['subId'] = sub_id
            if cab_name:
                params['cabinName'] = cab_name
            async with session.get(get_state,
                                   params=params,
                                   headers=self.auth_headers()) as resp:
                if DEBUG or VERBOSE:
                    print(f"GET state status: {resp.status}")
                resp = await resp.json()
                await asyncio.sleep(0)
                if DEBUG:
                    print("EOSCloudAPI: get_device_state - success")
                    self.pp.pprint(resp)
                return resp
