package com.erp.procurement.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

@Component
public class ProcurementEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(ProcurementEventPublisher.class);

    private final KafkaTemplate<String, ProcurementEvent> kafkaTemplate;
    private final String topic;

    public ProcurementEventPublisher(KafkaTemplate<String, ProcurementEvent> kafkaTemplate,
                                      @Value("${app.kafka.topic.procurement-events}") String topic) {
        this.kafkaTemplate = kafkaTemplate;
        this.topic = topic;
    }

    /**
     * Connects the producer (SASL login + cluster metadata) when the app becomes
     * ready instead of on the first business request. Spring only reports the
     * replica as ready for traffic after this listener returns, so a freshly
     * scaled-out replica never pays this cost inside a user's request.
     */
    @EventListener(ApplicationReadyEvent.class)
    public void warmUpProducer() {
        try {
            kafkaTemplate.partitionsFor(topic);
        } catch (Exception e) {
            log.warn("Kafka producer warm-up failed; it will connect on first send: {}", e.getMessage());
        }
    }

    public void publish(ProcurementEvent event) {
        String key = event.purchaseOrderId().toString();
        kafkaTemplate.send(topic, key, event).whenComplete((result, ex) -> {
            if (ex != null) {
                log.error("Failed to publish procurement event {} for PO {}: {}", event.eventType(), event.purchaseOrderId(), ex.getMessage(), ex);
            } else {
                log.debug("Published {} for PO {} at offset {}", event.eventType(), event.purchaseOrderId(),
                        result.getRecordMetadata().offset());
            }
        });
    }
}
