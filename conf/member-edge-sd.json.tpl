{
  "mode": "Edge",
  "cluster-id": @CLUSTER@,
  "num-shards-in-network": @SHARDS@,
  "plugin-kad-discovery": true,
  "anonymityLevel": "None",
  "kad-bootstrap-node": [@BOOTSTRAPS@],
  "kad-service-lookup-interval": @LOOKUP@,
  "discv5-discovery": false,
  "rendezvous": false,
  "peer-exchange": false,
  "dns-discovery": false,
  "tcp-port": @TCP_PORT@,
  "nat": "extip:@IP@",
  "log-level": "@LOG_LEVEL@"
}
