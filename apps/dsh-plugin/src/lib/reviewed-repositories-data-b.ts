import type { ReviewedRepository } from './reviewed-repositories.js'

// Reviewed static data; tuple fields are named in reviewed-repositories.ts.
// prettier-ignore
export const REVIEWED_REPOSITORIES_B: readonly ReviewedRepository[] = [
  {
    repository: "freqtrade/freqtrade-strategies", defaultBranch: "main",
    branchObservedAt: "2026-12-03T07:46:21.779417+00:00", defaultCommit: "f3340ce11f5bdf62f598522e64d1f5638eaa13f5",
    snapshots: [
      {
        commit: "f3340ce11f5bdf62f598522e64d1f5638eaa13f5", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "user_data/strategies/InformativeSample.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903", 35147, "root_license", ["GPL-v3-text"]],
          ["core_source", "user_data/strategies/InformativeSample.py", "1a96c6ecf7f6dd2afe086a31a80fd894811a81d88a7a2d814e69c8f3bebee564", 4773, null, []],
          ["repository_readme", "README.md", "50df38eb1b1ed410b5e41f55d8dd95e2a834cf89750781e38faa1b24a796b835", 4588, null, [], ["dependency_metadata", "repository_readme"]],
        ],
      },
    ],
  },
  {
    repository: "polakowo/vectorbt", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:22.875840+00:00", defaultCommit: "16eae937db92ce990db544af5ac9434b1b1f4226",
    snapshots: [
      {
        commit: "9ac1b697166b00911def494cf95937274218aa54", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "vectorbt/portfolio/nb.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE.md", "a914859a115b70e80956a3cbd613139ad74c04e5d1bd38da8bcc16725822ec84", 12321, "root_license", ["Apache-2.0-text", "Commons-Clause-condition"]],
          ["core_source", "vectorbt/portfolio/nb.py", "0286cdd49b099972f850fd9d7beebd719efa8f36d9eaa9a85671def7c2321700", 290860, null, []],
          ["dependency_metadata", "pyproject.toml", "65ff68a8e267310a5bc1699dcbac5583d438f0e2dbdd76f2e2d3c2a53c714281", 2236, null, []],
          ["dependency_metadata", "setup.py", "ccb3f666c6fd0bd1505548cfb5fd36743b3340b7d634183245e020b9b1c5d71d", 95, null, []],
          ["repository_readme", "README.md", "4978449a5dd9b7ef15944b5d152ed72902b118697fd27fb4b93ed82947e4e3df", 17538, null, []],
          ["repository_readme", "README.zh-CN.md", "6c4b4e0772cc2f94aa468ce8589d427caafa51f6299d7bdfffaef4af54d66522", 17124, null, []],
        ],
      },
      {
        commit: "16eae937db92ce990db544af5ac9434b1b1f4226", labels: ["optional_1.2.2_review", "current_default_branch"],
        defaultSourcePath: "vectorbt/portfolio/nb.py", defaultReadmePath: "README.md",
        versions: [
          ["observed_upstream_tag", "v1.2.2", null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE.md", "a914859a115b70e80956a3cbd613139ad74c04e5d1bd38da8bcc16725822ec84", 12321, "root_license", ["Apache-2.0-text", "Commons-Clause-condition"]],
          ["core_source", "vectorbt/portfolio/nb.py", "0286cdd49b099972f850fd9d7beebd719efa8f36d9eaa9a85671def7c2321700", 290860, null, []],
          ["dependency_metadata", "pyproject.toml", "e68645dc554969c62e2660136aef90522aba34a0c2a472d1a9a616e7486e5ed3", 2236, null, []],
          ["dependency_metadata", "setup.py", "ccb3f666c6fd0bd1505548cfb5fd36743b3340b7d634183245e020b9b1c5d71d", 95, null, []],
          ["core_source", "vectorbt/portfolio/base.py", "2fa60e4b4d6b58a8e720ff300e0587391a028ca9fc6e8a2b6529aa3d2321ec13", 248388, null, []],
          ["repository_readme", "README.md", "4978449a5dd9b7ef15944b5d152ed72902b118697fd27fb4b93ed82947e4e3df", 17538, null, []],
          ["repository_readme", "README.zh-CN.md", "6c4b4e0772cc2f94aa468ce8589d427caafa51f6299d7bdfffaef4af54d66522", 17124, null, []],
        ],
      },
    ],
  },
  {
    repository: "AI4Finance-Foundation/FinRL-Trading", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:23.771127+00:00", defaultCommit: "4409abe925c904e570be78ebfb5e77ac3491dff8",
    snapshots: [
      {
        commit: "4409abe925c904e570be78ebfb5e77ac3491dff8", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "src/strategies/execution_engine.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "ef3d97b5113a0f224425680aceb7a9ed3baaa4fd9aa21e8ff445cb963fddcbf5", 11352, "root_license", ["Apache-2.0-text"]],
          ["core_source", "src/strategies/execution_engine.py", "e12a00b1023ea3d3bb7e1bc0142de8eb072698b633a912a7fbd4b64cfa4d4d92", 17282, null, []],
          ["dependency_metadata", "setup.py", "1626e212f1272045bfd50f99b550d2dc967669c2ffaacd3dd2c23e87200457bc", 3647, null, []],
          ["repository_readme", "README.md", "87b6d384f7b9f98ab2d091cf52391c5a0246a342c61213bf5cf7eec1c366d6d2", 16808, null, []],
        ],
      },
    ],
  },
  {
    repository: "AI4Finance-Foundation/FinRL", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:24.524701+00:00", defaultCommit: "d08e638dc7cafd374a631d48573ad354b37687ad",
    snapshots: [
      {
        commit: "7e98df461cbc7772f16a545a2f13b521e5d0b8f4", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "486a06be9075686b75b35649de0adf9076508c5d0cc5b00af7928b7a96bffe65", 1093, "root_license", ["MIT-permission-text"]],
          ["core_source", "finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py", "ac04330b86cbadcd309a198d0ffa0d71647cb700c6efda1d22c3bdb4c485ce18", 4434, null, []],
          ["dependency_metadata", "setup.py", "0a38dc1618e090e5e58a950aa212eb7f03bf331a9beec36256b181b9cc8dfd50", 1850, null, []],
          ["repository_readme", "README.md", "498bb3870ec65e5b1a885d4faf4070f3c4f28ba4dab9558cb657b5e096d22063", 23178, null, []],
        ],
      },
      {
        commit: "d08e638dc7cafd374a631d48573ad354b37687ad", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "486a06be9075686b75b35649de0adf9076508c5d0cc5b00af7928b7a96bffe65", 1093, "root_license", ["MIT-permission-text"]],
          ["core_source", "finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py", "7b5d06c8712fbc2979f3d858c59846c6e591be6b8b88da13e1f7123b42cde396", 4760, null, []],
          ["dependency_metadata", "setup.py", "0a38dc1618e090e5e58a950aa212eb7f03bf331a9beec36256b181b9cc8dfd50", 1850, null, []],
          ["repository_readme", "README.md", "498bb3870ec65e5b1a885d4faf4070f3c4f28ba4dab9558cb657b5e096d22063", 23178, null, []],
        ],
      },
    ],
  },
  {
    repository: "AI4Finance-Foundation/FinRL-Meta", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:25.795165+00:00", defaultCommit: "fabd0077c1b6cb07d52d6de04315859705884696",
    snapshots: [
      {
        commit: "286fef6c828a02a2ccf807c05b292d8cb28f8e95", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "meta/env_crypto_trading/env_multiple_crypto.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "2a3183a35138275582698c16b07e9b33992d822434bb4c7728673c6204bb1848", 1083, "root_license", ["MIT-permission-text"]],
          ["core_source", "meta/env_crypto_trading/env_multiple_crypto.py", "b4baecaf2b36458662edc2fc851293675fc9186261858421af8e154c8e780710", 4549, null, []],
          ["dependency_metadata", "requirements.txt", "78b162ce8bc0fab32752b8655d7e05011f72a95e466d33364705f1524607fd2a", 580, null, []],
          ["repository_readme", "README.md", "1c23f322c615980c8bc630cce5438bf14f2d768e171b92b3e95145471c35ae43", 15107, null, []],
        ],
      },
      {
        commit: "fabd0077c1b6cb07d52d6de04315859705884696", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "meta/env_crypto_trading/env_multiple_crypto.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "2a3183a35138275582698c16b07e9b33992d822434bb4c7728673c6204bb1848", 1083, "root_license", ["MIT-permission-text"]],
          ["core_source", "meta/env_crypto_trading/env_multiple_crypto.py", "b4baecaf2b36458662edc2fc851293675fc9186261858421af8e154c8e780710", 4549, null, []],
          ["dependency_metadata", "requirements.txt", "78b162ce8bc0fab32752b8655d7e05011f72a95e466d33364705f1524607fd2a", 580, null, []],
          ["repository_readme", "README.md", "1c23f322c615980c8bc630cce5438bf14f2d768e171b92b3e95145471c35ae43", 15107, null, []],
        ],
      },
    ],
  },
  {
    repository: "AI4Finance-Foundation/FinRL_Crypto", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:25.998858+00:00", defaultCommit: "495a4286e293e55d334680d821b93ac658abff80",
    snapshots: [
      {
        commit: "495a4286e293e55d334680d821b93ac658abff80", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "drl_agents/elegantrl_models.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "2a3183a35138275582698c16b07e9b33992d822434bb4c7728673c6204bb1848", 1083, "root_license", ["MIT-permission-text"]],
          ["core_source", "drl_agents/elegantrl_models.py", "b939b3e2b10d6bb6cc1692e9bf9bf7cd77103c87ba34d58264f1c06b9026325d", 4764, null, []],
          ["core_source", "drl_agents/agents/AgentSAC.py", "742008697ad8d2a052fb07dd4b9b04ac63509704ae110750c8f8b181bcbd0050", 14711, null, []],
          ["dependency_metadata", "requirements.txt", "312511e762b343d45fec98939f9c068e3f8f65a38385bea65f0fbf60cd1e972d", 894, null, []],
          ["repository_readme", "README.md", "67351ef81a7d47fd8fd204d11df49da3b47c5d1d8b0c3daf14089cbbd38be685", 4952, null, []],
        ],
      },
    ],
  },
  {
    repository: "AI4Finance-Foundation/ElegantRL", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:27.515792+00:00", defaultCommit: "24228304867bdc80165de435a598ef90b1893598",
    snapshots: [
      {
        commit: "24228304867bdc80165de435a598ef90b1893598", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "elegantrl/agents/AgentDQN.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "0c6b3fda3363677b473fafb4a65e319cfaabdc617d43c865962d413cda663173", 602, "root_license", ["Apache-2.0-text"]],
          ["license_or_notice", "rlsolver/LICENSE", "2a3183a35138275582698c16b07e9b33992d822434bb4c7728673c6204bb1848", 1083, "subtree:rlsolver", ["MIT-permission-text"]],
          ["core_source", "elegantrl/agents/AgentDQN.py", "4c9ee461e27221e7b3740170071ed66426c9791682391f7a1a5f78c987de7c36", 12377, null, []],
          ["dependency_metadata", "setup.py", "4f03f803b691cfb8f62a6a3698de957682c6546ba7967d95ae5689cb62e663c9", 1274, null, []],
          ["repository_readme", "README.md", "d97643758fd7391772004d73fc3b3599984b8cfd96ce134b5b422bcefc98532b", 12382, null, []],
        ],
      },
    ],
  },
]
