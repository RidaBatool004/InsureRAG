# InsureRAG Load Testing and Performance Evaluation

## 1. Introduction

Load testing is used to observe how an application behaves when it receives multiple requests.

For InsureRAG, performance testing focuses on the question-answering workflow and the services involved in processing user queries.

The purpose is to observe response time, request completion, errors and application behavior under repeated requests.

## 2. Testing Objectives

The performance testing objectives include:

- Measuring API response time.
- Observing average request latency.
- Measuring P95 response latency.
- Identifying failed requests.
- Observing application behavior under repeated queries.
- Monitoring service performance.
- Identifying possible bottlenecks.
- Visualizing performance metrics through Grafana.

## 3. Performance Metrics

The following metrics are relevant to the evaluation.

| Metric | Description |
|---|---|
| Total Requests | Number of requests submitted |
| Successful Requests | Requests completed successfully |
| Failed Requests | Requests that returned errors |
| Average Latency | Average response time |
| P95 Latency | Response time within which 95% of requests complete |
| Request Rate | Number of requests processed per second |
| Error Rate | Percentage of failed requests |

### Average Latency

Average latency represents the mean time required to process requests.

### P95 Latency

P95 latency represents the response time below which 95% of the measured requests completed.

It helps identify slower responses that may not be visible through average latency alone.

### Error Rate

Error rate represents the proportion of requests that fail during testing.

## 4. Testing Environment

The performance experiments were conducted using the InsureRAG application and its Docker-based services.

The application includes:

- API Gateway.
- Generation service.
- Query Embedding service.
- Retrieval service.
- Qdrant.
- Prometheus.
- Grafana.

The actual response time depends on the local environment, network conditions, vector retrieval and the configured LLM provider.

## 5. Recorded Manual Performance Experiment

A previous manual experiment was performed using 20 requests.

The recorded results were:

| Metric | Recorded Result |
|---|---:|
| Total Requests | 20 |
| Average Latency | 1,531 ms |
| P95 Latency | 5,792 ms |
| Failed Requests | 0 |
| Error Rate | 0% |

**Important:** This experiment used the mock pipeline. It must not be presented as a real LLM pipeline benchmark.

Mock-mode results are useful for observing application behavior without treating external LLM response time as part of the measurement.

## 6. Real Pipeline Query Verification

The real pipeline was also tested by submitting a question through the Gateway.

Example question:

"What is the maximum coverage provided under the international travel insurance policy?"

The application returned:

- A generated answer.
- Source citations from the international travel policy.
- Eight retrieved results.
- No abstention.
- Real pipeline mode.
- Approximately 6.76 seconds query latency.

This verifies that the real question-answering workflow can execute successfully.

However, one successful query does not establish system-wide answer accuracy or performance under load.

## 7. End-to-End Evaluation

The end-to-end evaluation script was executed to test different types of questions.

The recorded results were:

| Test Category | Result |
|---|---|
| Frontend | PASS |
| Invalid PDF | PASS |
| Duplicate PDF | PASS |
| General policy question | PASS |
| Exclusion question | PASS |
| Structured table question | PASS |
| Cross-policy comparison | FAIL |
| Unanswerable question | PASS |
| Irrelevant question | PASS |

**Overall Result: 8 passed, 1 failed.**

The comparison test did not produce the expected supported answer and citations.

This indicates that cross-document comparison and context selection require further improvement.

## 8. Performance Monitoring

Grafana provides a Load Testing dashboard for observing performance-related metrics.

The monitoring setup also provides relevant information through the RAG Overview and Service Performance dashboards.

Important observations include:

- Request rate.
- Query latency.
- Error rate.
- Service availability.
- Retrieval activity.

Prometheus collects the metrics, while Grafana provides their visual representation.

## 9. Potential Performance Bottlenecks

Several components can affect the overall response time.

### 9.1 Query Embedding

The question must be converted into a vector before semantic retrieval.

Embedding generation contributes to the overall query latency.

### 9.2 Vector Retrieval

The Retrieval service searches Qdrant for relevant document chunks.

Retrieval configuration and the amount of stored information can affect search performance.

### 9.3 LLM Generation

The Generation service depends on the configured external LLM provider.

Network latency, model response time and output length can influence the total response time.

### 9.4 Context Selection

Retrieving relevant information is not sufficient if the final context does not contain all the evidence required to answer a question.

Complex comparisons may require better context selection and prompt construction.

## 10. Limitations of the Experiments

The current experiments have several limitations:

- The manual 20-request experiment used the mock pipeline.
- The real pipeline was verified through individual queries rather than a comprehensive real-pipeline load test.
- The number of real queries is insufficient for representative latency statistics.
- The end-to-end comparison test remains unsuccessful.
- External LLM performance depends on network conditions and provider availability.
- Longer-duration testing is required to evaluate system stability.

## 11. Future Performance Improvements

Potential improvements include:

- Conducting larger real-pipeline load tests.
- Increasing concurrent request testing.
- Improving retrieval parameters.
- Optimizing context selection.
- Reducing unnecessary prompt tokens.
- Monitoring resource utilization during testing.
- Comparing latency across individual services.
- Repeating experiments under controlled conditions.

## 12. Conclusion

The performance experiments provide an initial understanding of InsureRAG behavior.

The manual mock-mode experiment recorded zero failed requests across 20 requests, while the real pipeline was separately verified through a successful query.

The end-to-end evaluation identified a limitation in cross-policy comparison.

Further real-pipeline load testing and retrieval improvements are required before making production-scale performance claims.