/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "micro-radar-android"
include(":app")
