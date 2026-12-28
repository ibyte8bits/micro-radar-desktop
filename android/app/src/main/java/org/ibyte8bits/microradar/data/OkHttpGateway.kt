/*
 * Micro Radar Android
 * Copyright (C) 2026 Ken Stephens
 *
 * SPDX-License-Identifier: GPL-3.0-only
 */

package org.ibyte8bits.microradar.data

import okhttp3.FormBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.ibyte8bits.microradar.core.HttpClient
import org.ibyte8bits.microradar.core.HttpResponse
import org.ibyte8bits.microradar.core.USER_AGENT
import java.util.concurrent.TimeUnit

class OkHttpGateway(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build(),
) : HttpClient {
    override fun get(
        url: String,
        params: Map<String, String>,
        headers: Map<String, String>,
    ): HttpResponse {
        val builder = url.toHttpUrl().newBuilder()
        params.forEach { (key, value) -> builder.addQueryParameter(key, value) }
        val request = Request.Builder()
            .url(builder.build())
            .header("User-Agent", USER_AGENT)
            .apply { headers.forEach { (k, v) -> header(k, v) } }
            .get()
            .build()
        return execute(request)
    }

    override fun postForm(
        url: String,
        form: Map<String, String>,
        headers: Map<String, String>,
    ): HttpResponse {
        val body = FormBody.Builder().apply {
            form.forEach { (key, value) -> add(key, value) }
        }.build()
        val request = Request.Builder()
            .url(url)
            .header("User-Agent", USER_AGENT)
            .apply { headers.forEach { (k, v) -> header(k, v) } }
            .post(body)
            .build()
        return execute(request)
    }

    override fun postJson(
        url: String,
        json: String,
        headers: Map<String, String>,
    ): HttpResponse {
        val media = "application/json; charset=utf-8".toMediaType()
        val request = Request.Builder()
            .url(url)
            .header("User-Agent", USER_AGENT)
            .apply { headers.forEach { (k, v) -> header(k, v) } }
            .post(json.toRequestBody(media))
            .build()
        return execute(request)
    }

    private fun execute(request: Request): HttpResponse {
        client.newCall(request).execute().use { response ->
            val headerMap = mutableMapOf<String, String>()
            for (name in response.headers.names()) {
                headerMap[name] = response.header(name).orEmpty()
            }
            return HttpResponse(
                code = response.code,
                body = response.body?.string().orEmpty(),
                headers = headerMap,
            )
        }
    }
}
