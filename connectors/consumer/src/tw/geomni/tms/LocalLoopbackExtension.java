package tw.geomni.tms;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebServer;
import org.eclipse.edc.web.jetty.JettyService;
/** Keep all laptop management, protocol, control and health listeners private. */
public class LocalLoopbackExtension implements ServiceExtension {
 @Inject private WebServer server;
 public void initialize(ServiceExtensionContext context) {
  if(!(server instanceof JettyService))throw new IllegalStateException("Loopback binding requires Jetty");
  ((JettyService)server).addConnectorConfigurationCallback(c->c.setHost("127.0.0.1"));
 }
}
