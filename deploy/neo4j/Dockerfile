# Neo4j for the review graph, as a Render private service.
# The password comes from GRAPH_PASSWORD, which the Blueprint generates.
FROM neo4j:2025.09
COPY start.sh /dharatal-start.sh
RUN chmod +x /dharatal-start.sh
ENTRYPOINT ["tini", "-g", "--", "/dharatal-start.sh"]
CMD ["neo4j"]
