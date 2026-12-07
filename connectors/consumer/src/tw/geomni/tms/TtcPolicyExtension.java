package tw.geomni.tms;

import java.nio.file.Path;
import java.time.Instant;
import com.fasterxml.jackson.databind.JsonNode;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.system.*;
import org.eclipse.edc.policy.engine.spi.*;
import org.eclipse.edc.policy.model.*;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.*;

/** Resolve authorized participants from the live contract, not a fixed demo consumer. */
public class TtcPolicyExtension implements ServiceExtension {
 public static final String OPERAND="https://geomni.tw/ttc/approvedContract";
 @Inject private PolicyEngine engine;
 @Inject private RuleBindingRegistry bindings;
 private TtcClient client;
 private String own, providerId;
 public void initialize(ServiceExtensionContext context) {
  var c=context.getConfig(); var base=c.getString("ttc.base.url","");
  if(base.isBlank()) return;
  try { client=new TtcClient(base,c.getString("ttc.client.id"),Path.of(c.getString("ttc.private.key.path")),c.getBoolean("ttc.isolated.http",false)); }
  catch(Exception e) { throw new IllegalStateException("TTC integration configuration invalid"); }
  own=c.getString("edc.participant.id"); providerId=c.getString("ttc.provider.participant.id");
  bindings.bind("http://www.w3.org/ns/odrl/2/use",ContractNegotiationPolicyContext.NEGOTIATION_SCOPE);
  bindings.bind("http://www.w3.org/ns/odrl/2/use",TransferProcessPolicyContext.TRANSFER_SCOPE);
  bindings.bind(OPERAND,ContractNegotiationPolicyContext.NEGOTIATION_SCOPE);
  bindings.bind(OPERAND,TransferProcessPolicyContext.TRANSFER_SCOPE);
  engine.registerFunction(ContractNegotiationPolicyContext.class,Permission.class,OPERAND,(op,value,rule,ctx)->check(op,value,ctx.participantAgent().getIdentity()));
  engine.registerFunction(TransferProcessPolicyContext.class,Permission.class,OPERAND,(op,value,rule,ctx)->check(op,value,ctx.participantAgent().getIdentity()));
 }
 private boolean check(Operator op,Object value,String peer) {
  if(op!=Operator.EQ || peer==null) return false;
  try {
   var parts=value.toString().split(":"); if(parts.length!=3) return false;
   long id=Long.parseLong(parts[0]),product=Long.parseLong(parts[1]),version=Long.parseLong(parts[2]);
   var c=client.eligibility(id);
   String providerId=c.path("provider_participant").asText();
   if(providerId.isBlank()) return false;
   String consumer;
   if(own.equals(providerId)) consumer=peer;
   else if(peer.equals(providerId)) consumer=own;
   else return false;
   boolean registered=false;
   for(JsonNode participant:c.path("consumer_participants")) if(consumer.equals(participant.asText())) registered=true;
   if(!registered || c.path("constraints").size()!=0) return false;
   return TtcClient.matches(c,id,product,version,c.path("provider_org_id").asLong(),c.path("applicant_org_id").asLong(),Instant.now().getEpochSecond());
  } catch(Exception e) { return false; }
 }
}
