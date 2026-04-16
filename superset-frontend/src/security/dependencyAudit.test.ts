/**
 * Licensed to the Apache Software Foundation (ASF) under one
 * or more contributor license agreements.  See the NOTICE file
 * distributed with this work for additional information
 * regarding copyright ownership.  The ASF licenses this file
 * to you under the Apache License, Version 2.0 (the
 * "License"); you may not use this file except in compliance
 * with the License.  You may obtain a copy of the License at
 *
 *   http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing,
 * software distributed under the License is distributed on an
 * "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
 * KIND, either express or implied.  See the License for the
 * specific language governing permissions and limitations
 * under the License.
 */

import fs from 'fs';
import path from 'path';
import semverLib from 'semver';

/**
 * Verifies that security-sensitive dependencies are pinned to versions
 * that resolve known CVEs. These overrides are defined in package.json
 * to protect against transitive dependency vulnerabilities.
 *
 * CVEs addressed:
 * - postcss: CVE-2023-44270 (ReDoS) — fixed in >= 8.4.31
 * - loader-utils: CVE-2022-37601 (Prototype Pollution) — fixed in >= 1.4.1
 * - json5: CVE-2022-46175 (Prototype Pollution) — fixed in >= 1.0.2
 * - semver: CVE-2022-25883 (ReDoS) — fixed in >= 5.7.2
 */

interface PackageJson {
  overrides?: Record<string, string>;
}

const REQUIRED_OVERRIDES: Record<string, string> = {
  postcss: '>=8.4.31',
  'loader-utils': '>=1.4.1',
  json5: '>=1.0.2',
  semver: '>=5.7.2',
};

test('package.json contains security overrides for CVE-affected dependencies', () => {
  const pkgPath = path.resolve(__dirname, '../../package.json');
  const pkg: PackageJson = JSON.parse(fs.readFileSync(pkgPath, 'utf-8'));

  expect(pkg.overrides).toBeDefined();

  Object.entries(REQUIRED_OVERRIDES).forEach(([dep, requiredRange]) => {
    expect(pkg.overrides).toHaveProperty(dep);
    expect(pkg.overrides![dep]).toBe(requiredRange);
  });
});

test('lockfile versions of CVE-affected packages satisfy safe ranges', () => {
  const lockPath = path.resolve(__dirname, '../../package-lock.json');
  const lock = JSON.parse(fs.readFileSync(lockPath, 'utf-8'));
  const packages: Record<string, { version: string }> = lock.packages || {};

  const safeRanges: Record<string, string> = {
    postcss: '>=8.4.31',
    'loader-utils': '>=1.4.1',
    json5: '>=1.0.2',
    semver: '>=5.7.2',
  };

  const vulnerableInstances: string[] = [];

  Object.entries(safeRanges).forEach(([dep, range]) => {
    Object.entries(packages).forEach(([pkgPath, info]) => {
      const pkgName = pkgPath.split('node_modules/').pop();
      if (pkgName === dep && info.version) {
        if (!semverLib.satisfies(info.version, range)) {
          vulnerableInstances.push(
            `${pkgPath}@${info.version} does not satisfy ${range}`,
          );
        }
      }
    });
  });

  expect(vulnerableInstances).toEqual([]);
});
