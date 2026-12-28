/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

val AppJson = Json {
    ignoreUnknownKeys = true
    isLenient = true
}

fun parseJsonElement(text: String): JsonElement? {
    return try {
        AppJson.parseToJsonElement(text)
    } catch (_: Exception) {
        null
    }
}

fun JsonElement?.asObject(): JsonObject? = this as? JsonObject

fun JsonElement?.asArray(): JsonArray? = this as? JsonArray

fun JsonObject.str(key: String): String {
    val value = this[key] ?: return ""
    if (value is JsonNull) return ""
    return try {
        value.jsonPrimitive.contentOrNull?.trim().orEmpty()
    } catch (_: Exception) {
        value.toString().trim()
    }
}

fun JsonObject.optDouble(key: String): Double? {
    val value = this[key] ?: return null
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.doubleOrNull ?: prim.contentOrNull?.toDoubleOrNull()
    } catch (_: Exception) {
        null
    }
}

fun JsonObject.optInt(key: String): Int? {
    val value = this[key] ?: return null
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.intOrNull ?: prim.contentOrNull?.toDoubleOrNull()?.toInt()
    } catch (_: Exception) {
        null
    }
}

fun JsonObject.optBool(key: String): Boolean? {
    val value = this[key] ?: return null
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.booleanOrNull ?: when (prim.contentOrNull?.lowercase()) {
            "true", "1", "yes" -> true
            "false", "0", "no" -> false
            else -> null
        }
    } catch (_: Exception) {
        null
    }
}

fun JsonArray.optString(index: Int): String {
    if (index !in indices) return ""
    val value = this[index]
    if (value is JsonNull) return ""
    return try {
        value.jsonPrimitive.contentOrNull?.trim().orEmpty()
    } catch (_: Exception) {
        ""
    }
}

fun JsonArray.optDouble(index: Int): Double? {
    if (index !in indices) return null
    val value = this[index]
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.doubleOrNull ?: prim.contentOrNull?.toDoubleOrNull()
    } catch (_: Exception) {
        null
    }
}

fun JsonArray.optInt(index: Int): Int? {
    if (index !in indices) return null
    val value = this[index]
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.intOrNull ?: prim.contentOrNull?.toDoubleOrNull()?.toInt()
    } catch (_: Exception) {
        null
    }
}

fun JsonArray.optBool(index: Int): Boolean? {
    if (index !in indices) return null
    val value = this[index]
    if (value is JsonNull) return null
    return try {
        val prim = value.jsonPrimitive
        prim.booleanOrNull ?: when (prim.contentOrNull?.lowercase()) {
            "true", "1" -> true
            "false", "0" -> false
            else -> null
        }
    } catch (_: Exception) {
        null
    }
}

fun JsonElement?.isNullish(): Boolean = this == null || this is JsonNull

fun JsonObject.childObject(key: String): JsonObject? = this[key].asObject()

fun JsonObject.childArray(key: String): JsonArray? = this[key].asArray()
